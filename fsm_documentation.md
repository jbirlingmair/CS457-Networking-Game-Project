```mermaid
flowchart TD
    A[Server starts] -->|Server started and listening| B(Waiting for players)
    B -->|First CONNECT sets five-digit match ID| C[Wait for matching player]
    C -->|Mismatched ID: ERROR; allow retry| C
    C -->|Second CONNECT has same match ID| F[Server waits for ship placements]
    C -->|DISCONNECT| B
    F -->|GAME_START| F
    F -->|DISCONNECT| B
    F -->|PLACE_SHIP| G[Board updated]
    G -->|PLACE_SHIP| G
    G -->|ERROR| G
    G -->|Both fleets placed; Player 2 active| H[Wait for guesses]
    H -->|PLAYER_TURN from active player| I[Hit or miss]
    I -->|TURN_RESULT; switch active player| H
    I -->|ERROR| H
    H -->|All ships sunk| J[Game is over]
    J --> B
    G -->|DISCONNECT| DIS[Disconnected]
    H -->|DISCONNECT| DIS
    DIS -->|Notify remaining player; reset waiting match| B
```
