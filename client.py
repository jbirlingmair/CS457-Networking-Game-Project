# Battleship game client

import argparse
import json
import socket
import sys
import time
from typing import Dict, Optional


BOARD_SIZE = 12
SHIPS = (
    ("Carrier", 5),
    ("Battleship", 4),
    ("Cruiser", 3),
    ("Submarine", 3),
    ("Destroyer", 2),
)


class BattleshipClient:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.sock: Optional[socket.socket] = None
        self.receive_buffer = bytearray()
        self.connection_lost = False
        self.match_id: Optional[str] = None
        self.player_id: Optional[int] = None
        self.phase = "CONNECTING"
        self.own_board = [["~" for _ in range(BOARD_SIZE)] for _ in range(BOARD_SIZE)]
        self.guess_board = [["~" for _ in range(BOARD_SIZE)] for _ in range(BOARD_SIZE)]
        self.ship_locations: Dict[str, list[tuple[int, int]]] = {}
        self.placed_ship_names: set[str] = set()
        self.active_player: Optional[int] = None

    def packet(self, packet_type: str, contents: object = None) -> dict:
        return {
            "packet_type": packet_type,
            "player_id": f"P{self.player_id + 1}" if self.player_id is not None else "UNKNOWN",
            "contents": contents if contents is not None else {},
            "timestamp": int(time.time()),
        }

    def connect(self, match_id: str) -> bool:
        try:
            resolved_ip = socket.gethostbyname(self.host)
        except socket.gaierror:
            print(
                f"[ERROR] Unable to resolve DNS hostname '{self.host}'. "
                "Check DNS configuration or verify the hostname spelling."
            )
            return False

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            sock.connect((resolved_ip, self.port))
            sock.settimeout(None)
            self.sock = sock
        except (socket.timeout, ConnectionRefusedError, OSError) as exc:
            print(f"[ERROR] Unable to connect to {resolved_ip}:{self.port}: {exc}")
            return False

        self.match_id = match_id
        if self.send_packet("CONNECT", {"match_id": match_id}):
            return True
        sock.close()
        self.sock = None
        return False

    def prompt_match_id(self) -> Optional[str]:
        while True:
            try:
                match_id = input("Enter 5-digit match ID: ").strip()
            except (EOFError, KeyboardInterrupt):
                return None
            if len(match_id) == 5 and all("0" <= digit <= "9" for digit in match_id):
                return match_id
            print("[ERROR] Match ID must be exactly five digits.")

    def send_packet(self, packet_type: str, contents: object = None) -> bool:
        if self.sock is None:
            raise RuntimeError("Client socket is not connected")
        payload = json.dumps(self.packet(packet_type, contents), separators=(",", ":")).encode("utf-8") + b"\n"
        try:
            self.sock.sendall(payload)
        except (BrokenPipeError, ConnectionResetError, OSError) as exc:
            print(f"\n[ERROR] Unable to send to server: {exc}")
            print("[INFO] Restart the client and use the same match ID within 90 seconds to resume.")
            self.connection_lost = True
            return False
        return True

    def receive_packet(self) -> Optional[dict]:
        if self.sock is None:
            return None
        while b"\n" not in self.receive_buffer:
            try:
                data = self.sock.recv(4096)
            except (ConnectionResetError, BrokenPipeError, socket.timeout, OSError) as exc:
                print(f"\n[ERROR] Server connection failed: {exc}")
                print("[INFO] Restart the client and use the same match ID within 90 seconds to resume.")
                self.connection_lost = True
                return None
            if not data:
                print("\n[ERROR] Server closed the connection")
                print("[INFO] Restart the client and use the same match ID within 90 seconds to resume.")
                self.connection_lost = True
                return None
            self.receive_buffer.extend(data)

        line, _, remaining = self.receive_buffer.partition(b"\n")
        self.receive_buffer = bytearray(remaining)
        try:
            packet = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            print("[ERROR] Received malformed JSON packet")
            return None
        if not isinstance(packet, dict):
            print("[ERROR] Received an invalid packet")
            return None
        return packet

    def receive_game_packet(self) -> Optional[dict]:
        while True:
            packet = self.receive_packet()
            if packet is None:
                return None
            packet_type = packet.get("packet_type")
            contents = packet.get("contents", {})
            if packet_type == "OPPONENT_DISCONNECTED":
                print(
                    f"\n[INFO] Player {contents.get('player_id', '?') + 1 if isinstance(contents.get('player_id'), int) else '?'} "
                    f"disconnected. Waiting up to {contents.get('reconnect_timeout', 90)} seconds for reconnection."
                )
                continue
            if packet_type == "OPPONENT_RECONNECTED":
                print("\n[INFO] Your opponent reconnected. The match is resuming.")
                continue
            return packet

    def restore_player_state(self, contents: dict) -> None:
        for placement in contents.get("placed_ships", []):
            if not isinstance(placement, dict):
                continue
            ship_name = placement.get("ship")
            coordinates = placement.get("coordinates")
            orientation = placement.get("orientation")
            if (
                not isinstance(ship_name, str)
                or ship_name not in dict(SHIPS)
                or not isinstance(coordinates, dict)
                or orientation not in ("horizontal", "vertical")
            ):
                continue
            row, col = coordinates.get("row"), coordinates.get("col")
            if not isinstance(row, int) or not isinstance(col, int):
                continue
            ship_length = dict(SHIPS)[ship_name]
            cells = []
            for offset in range(ship_length):
                ship_row = row + offset if orientation == "vertical" else row
                ship_col = col + offset if orientation == "horizontal" else col
                if not (0 <= ship_row < BOARD_SIZE and 0 <= ship_col < BOARD_SIZE):
                    break
                cells.append((ship_row, ship_col))
            if len(cells) != ship_length:
                continue
            for ship_row, ship_col in cells:
                self.own_board[ship_row][ship_col] = "S"
            self.ship_locations[ship_name] = cells
            self.placed_ship_names.add(ship_name)

        for guess in contents.get("previous_guesses", []):
            if not isinstance(guess, dict):
                continue
            row, col = guess.get("row"), guess.get("col")
            if (
                isinstance(row, int)
                and isinstance(col, int)
                and 0 <= row < BOARD_SIZE
                and 0 <= col < BOARD_SIZE
            ):
                self.guess_board[row][col] = "X" if guess.get("result") == "hit" else "o"

        for shot in contents.get("incoming_shots", []):
            if not isinstance(shot, dict):
                continue
            row, col = shot.get("row"), shot.get("col")
            if (
                isinstance(row, int)
                and isinstance(col, int)
                and 0 <= row < BOARD_SIZE
                and 0 <= col < BOARD_SIZE
            ):
                self.own_board[row][col] = "X" if shot.get("result") == "hit" else "o"

    def show_reconnect_expired(self, packet: dict) -> None:
        message = packet.get("contents", {}).get(
            "message",
            "The reconnect window expired; this match has ended.",
        )
        print(f"\n[INFO] {message}")

    def parse_coordinate(self, text: str) -> Optional[tuple[int, int]]:
        text = text.strip().upper()
        if not text:
            return None
        import re
        match = re.fullmatch(r"([A-L])(1|2|3|4|5|6|7|8|9|10|11|12)", text)
        if not match:
            return None
        row = ord(match.group(1)) - ord("A")
        col = int(match.group(2)) - 1
        return row, col

    def board_lines(self, board: list[list[str]]) -> list[str]:
        lines = ["    " + " ".join(f"{col + 1:2}" for col in range(BOARD_SIZE))]
        for row in range(BOARD_SIZE):
            lines.append(
                f"{chr(65 + row):>2}  "
                + " ".join(f"{cell:>2}" for cell in board[row])
            )
        return lines

    def print_board(self, title: str, board: list[list[str]]) -> None:
        print(title)
        print("Legend: ~ water, S ship, X hit, o miss")
        for line in self.board_lines(board):
            print(line)

    def print_game_boards(self) -> None:
        self.print_board("YOUR FLEET", self.own_board)
        print()
        self.print_board("YOUR GUESSES", self.guess_board)

    def place_ships(self) -> bool:
        self.phase = "SHIP_PLACEMENT"
        print("\nPlace your ships.")
        print("Coordinates use row/column notation such as A1 or L12.")
        self.print_board("Your Fleet", self.own_board)

        for ship_name, ship_length in SHIPS:
            if ship_name in self.placed_ship_names:
                continue
            while True:
                print(f"\nPlace {ship_name} (length {ship_length})")
                try:
                    coordinate_text = input("  Start coordinate (A1-L12): ").strip()
                    orientation = input("  Orientation (horizontal/vertical): ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    self.disconnect()
                    return False

                coordinate = self.parse_coordinate(coordinate_text)
                if coordinate is None:
                    print("[ERROR] Invalid coordinate. Use a value from A1 to L12.")
                    continue
                if orientation not in ("horizontal", "vertical"):
                    print("[ERROR] Orientation must be horizontal or vertical.")
                    continue

                row, col = coordinate
                if not self.send_packet("PLACE_SHIP", {
                    "ship": ship_name,
                    "coordinates": {"row": row, "col": col},
                    "orientation": orientation,
                }):
                    return False
                response = self.receive_game_packet()
                if response is None:
                    return False
                if response.get("packet_type") == "MATCH_EXPIRED":
                    self.show_reconnect_expired(response)
                    return False

                packet_type = response.get("packet_type")
                if packet_type == "ERROR":
                    message = response.get("contents", {}).get("message", "Invalid ship placement")
                    print(f"[ERROR] {message}")
                    continue
                if packet_type == "PLACE_ACCEPTED":
                    ship_cells = []
                    for offset in range(ship_length):
                        ship_row = row + offset if orientation == "vertical" else row
                        ship_col = col + offset if orientation == "horizontal" else col
                        ship_cells.append((ship_row, ship_col))
                        self.own_board[ship_row][ship_col] = "S"
                    self.ship_locations[ship_name] = ship_cells
                    self.placed_ship_names.add(ship_name)
                    print(f"Placed {ship_name}.")
                    self.print_board("Your Fleet", self.own_board)
                    break
                if packet_type == "SHIPS_PLACED":
                    self.placed_ship_names.add(ship_name)
                    break
                print(f"[ERROR] Unexpected placement response: {packet_type}")

        self.phase = "WAITING"
        print("\nShips placed. Waiting for both players and the first turn...")
        return True

    def disconnect(self) -> None:
        if self.sock is not None:
            try:
                self.send_packet("DISCONNECT", {"reason": "client exit"})
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            self.sock.close()
            self.sock = None

    def play_turn(self) -> bool:
        print("\nYour Turn")
        while True:
            try:
                text = input("  Guess coordinate (A1-L12): ").strip()
            except (EOFError, KeyboardInterrupt):
                self.disconnect()
                return False
            coordinate = self.parse_coordinate(text)
            if coordinate is None:
                print("[ERROR] Invalid coordinate. Use a value from A1 to L12.")
                continue
            row, col = coordinate
            if not self.send_packet("PLAYER_TURN", {
                "coordinates": {"row": row, "col": col},
            }):
                return False
            response = self.receive_game_packet()
            if response is None:
                return False
            packet_type = response.get("packet_type")
            if packet_type == "MATCH_EXPIRED":
                self.show_reconnect_expired(response)
                return False
            if packet_type == "ERROR":
                message = response.get("contents", {}).get("message", "Invalid guess")
                print(f"[ERROR] {message}")
                continue
            if packet_type == "TURN_RESULT":
                self.show_turn_result(response)
                return True
            if packet_type == "GAME_OVER":
                self.show_game_over(response)
                return False
            print(f"[ERROR] Unexpected turn response: {packet_type}")

    def show_turn_result(self, packet: dict) -> None:
        contents = packet.get("contents", {})
        shooter = contents.get("shooter")
        coordinate = contents.get("coordinates", {})
        row = coordinate.get("row")
        col = coordinate.get("col")
        result = contents.get("result")
        active = contents.get("active_player")
        self.active_player = active

        if (
            isinstance(row, int)
            and isinstance(col, int)
            and 0 <= row < BOARD_SIZE
            and 0 <= col < BOARD_SIZE
        ):
            mark = "X" if result == "hit" else "o"
            if shooter == self.player_id:
                self.guess_board[row][col] = mark
            elif isinstance(shooter, int):
                self.own_board[row][col] = mark

        print(
            f"Player {shooter + 1 if isinstance(shooter, int) else '?'} "
            f"guessed {chr(65 + row)}{col + 1}: {result}"
            if isinstance(row, int) and isinstance(col, int)
            else f"Turn result: {result}"
        )
        sunk = contents.get("sunk_ships", [])
        if sunk:
            print(f"Sunk: {', '.join(sunk)}")
        if active == self.player_id:
            print("Your Turn")
        elif isinstance(active, int):
            print(f"Waiting for Player {active + 1}...")
        self.print_game_boards()

    def show_game_over(self, packet: dict) -> None:
        contents = packet.get("contents", {})
        winner = contents.get("winner")
        reason = contents.get("reason", "")
        if winner == self.player_id:
            print("\nGAME OVER: You win!")
        else:
            print("\nGAME OVER: You lose.")
        print(f"Reason: {reason}")
        self.print_game_boards()

    def run(self) -> int:
        try:
            match_id = self.prompt_match_id()
            if match_id is None:
                return 0
            if not self.connect(match_id):
                return 1

            print(f"Connected to {self.host}:{self.port}")
            while True:
                packet = self.receive_packet()
                if packet is None:
                    return 1
                packet_type = packet.get("packet_type")
                contents = packet.get("contents", {})

                if packet_type == "CONN_WAIT":
                    self.player_id = contents.get("player_id", self.player_id)
                    waiting_for = 1 if self.player_id == 1 else 2
                    print(
                        f"Waiting for Player {waiting_for} to join "
                        f"match {self.match_id}..."
                    )

                elif packet_type == "CONN_CONFIRM":
                    if isinstance(contents.get("player_id"), int):
                        self.player_id = contents["player_id"]
                    print(f"Both players joined match {contents.get('match_id')}.")

                elif packet_type == "GAME_START":
                    self.phase = "SHIP_PLACEMENT"
                    self.active_player = contents.get("active_player")
                    self.restore_player_state(contents)
                    if not self.place_ships():
                        return 1 if self.connection_lost else 0

                elif packet_type == "SHIPS_PLACED":
                    self.phase = "PLAYING"
                    self.active_player = contents.get("active_player")
                    self.restore_player_state(contents)
                    print("\nAll ships are placed. The game begins.")
                    self.print_game_boards()
                    if self.active_player == self.player_id:
                        if not self.play_turn():
                            return 1 if self.connection_lost else 0
                    else:
                        if isinstance(self.active_player, int):
                            print(f"Player {self.active_player + 1} takes the first turn.")
                            print(f"Waiting for Player {self.active_player + 1}...")

                elif packet_type == "TURN_RESULT":
                    self.show_turn_result(packet)
                    if self.active_player == self.player_id:
                        if not self.play_turn():
                            return 1 if self.connection_lost else 0

                elif packet_type == "GAME_OVER":
                    self.show_game_over(packet)
                    self.disconnect()
                    return 0

                elif packet_type == "OPPONENT_DISCONNECTED":
                    player_id = contents.get("player_id")
                    player_name = player_id + 1 if isinstance(player_id, int) else "?"
                    print(
                        f"\n[INFO] Player {player_name} disconnected. "
                        f"Waiting up to {contents.get('reconnect_timeout', 90)} seconds for reconnection."
                    )

                elif packet_type == "OPPONENT_RECONNECTED":
                    print("\n[INFO] Your opponent reconnected. The match is resuming.")

                elif packet_type == "MATCH_EXPIRED":
                    self.show_reconnect_expired(packet)
                    self.disconnect()
                    return 0

                elif packet_type == "ERROR":
                    message = contents.get("message", "Unknown server error")
                    print(f"[ERROR] {message}")
                    if self.player_id is None and contents.get("retryable") is True:
                        match_id = self.prompt_match_id()
                        if match_id is None:
                            return 0
                        self.match_id = match_id
                        if not self.send_packet("CONNECT", {"match_id": match_id}):
                            return 1
                    elif self.player_id is None:
                        return 1

                else:
                    print(f"[ERROR] Unexpected packet type: {packet_type}")

        except KeyboardInterrupt:
            print("\nDisconnecting.")
            self.disconnect()
            return 0
        finally:
            if self.sock is not None:
                self.sock.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Two-player Battleship client")
    parser.add_argument("-i", "--hostname", required=True, help="Server DNS hostname")
    parser.add_argument("-p", "--port", type=int, required=True, help="Server TCP port")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    return args


def main() -> int:
    args = parse_args()
    client = BattleshipClient(args.hostname, args.port)
    return client.run()


if __name__ == "__main__":
    raise SystemExit(main())
