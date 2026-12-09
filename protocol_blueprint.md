# Transport Layer & Packet Framing Mechanism
- **Transport Protocol:** TCP
- **Serialization Format:** Structured JSON
- **Framing Rule Requirement:** Newline-Delimited JSON. Every JSON object is UTF-8 encoded and terminated by a newline character \n (0x0A). The receiver accumulates incoming bytes into a stream buffer until a \n is encountered, extracts the complete line, and deserializes the JSON object.

# Application Messages
| Message Type | Direction | Purpose & Description |
| --- | --- | --- |
| `CONNECT` | Client -> Server | Client requests to join using a five-digit string match ID. The first client sets the server's waiting match ID; the second must submit the same ID. |
| `CONN_WAIT` | Server -> Client | Server confirms the match ID and tells the first client it is waiting for the other player. |
| `CONN_CONFIRM` | Server -> Client | Server confirms that both clients joined the same match. |
| `GAME_START` | Server -> Client | The server informs both clients that ship placement begins; Player 2 will take the first turn after both fleets are placed. |
| `PLACE_SHIP` | Client -> Server | The client tells the server the coordinates and orientation, and which ship, the player has placed. |
| `PLACE_ACCEPTED` | Server -> Client | The server confirms that a ship placement is valid and reports the player's remaining ships. |
| `SHIPS_PLACED` | Server -> Client | The server tells the client that all ships for both players have been placed and the game will begin. |
| `PLAYER_TURN` | Client -> Server | The client tells the server which coordinate they are guessing to strike. |
| `TURN_RESULT` | Server -> Client | The server tells the client whether the previously guessed coordinate is a hit or a miss. |
| `ERROR` | Server -> Client | Server tells the client that there is an error, like bad guess, garbled message, or other error. |
| `DISCONNECT` | Client -> Server | The clients informs the server of an intentional disconnect. |
| `GAME_OVER` | Server -> Client | The server informs the client that the game is over, how many hits/misses they had, and who won. |
| `OPPONENT_DISCONNECTED` | Server -> Client | Notifies the connected player that their opponent has 90 seconds to reconnect using the same match ID. Turns pause during the reconnect window. |
| `OPPONENT_RECONNECTED` | Server -> Client | Notifies the connected player that the opponent has rejoined. |
| `MATCH_EXPIRED` | Server -> Client | Ends the match without a winner when the reconnect window expires. |

When a player reconnects with the same match ID before the deadline, the server restores that player's slot and sends the current phase. `GAME_START` and `SHIPS_PLACED` include `placed_ships`, `previous_guesses`, and `incoming_shots` so the client can restore both board views. The authoritative boards, placements, guesses, and active player remain on the server while disconnected.

# Concrete Message Example
```json
{
  "packet_type": "CONNECT",
  "player_id": "AAAAFFFF",
  "contents": {
    "match_id": "01234"
  },
  "timestamp": 1800000000 
}
```
