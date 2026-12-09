```mermaid
sequenceDiagram
    autonumber
    actor Client1 as Client 1 (Player 1)
    participant Server as Game Server
    actor Client2 as Client 2 (Player 2)

    Client2->>Server: PLAYER_TURN (row: A, col: 2)
    Note over Server: Is it Player 2's turn? Is guess<br>an unguessed spot?
    alt Valid Move
        Note over Server: Game state: Player 1 board at guessed <br>spot either hit or miss.
        Server-->>Client1: TURN_RESULT (Board, Turn: Player 1)
        Server-->>Client2: TURN_RESULT (Board, Turn: Player 1)
    else Game over
        Note over Server: Last ship of player 1 was sunk
        Server-->>Client1: GAME_OVER (Player 2 wins)
        Server-->>Client2: GAME_OVER (Player 2 wins)
    else Client disconnects
        Note over Server: Preserve match state and pause turns for 90 seconds
        Server-->>Client1: OPPONENT_DISCONNECTED (90 second reconnect window)
        Client2->>Server: CONNECT (same five-digit match ID)
        Server-->>Client1: OPPONENT_RECONNECTED
        Server-->>Client2: Current phase and saved player state
    else Reconnect window expires
        Server-->>Client1: MATCH_EXPIRED (no winner)
    else Bad guess / bad message / server error / Turn out of order
        Server-->>Client1: ERROR ("Already guessed / bad message <br>/ server error")
    end
```
