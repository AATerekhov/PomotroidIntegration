# Component communication

The following Mermaid diagram describes the intended communication between the main PomotroidIntegration components. Components and flows marked as planned are not implemented yet.

```mermaid
flowchart TB
    subgraph Windows["Windows workstation"]
        direction LR

        Pomotroid["Pomotroid<br/>external desktop application"]

        subgraph Agent["Pomotroid.Agent - .NET 10 Worker"]
            direction LR

            Client["WebSocket client"]
            Parser["State deserializer"]
            Detector["Lifecycle transition detector"]
            Outbox[("Local durable outbox<br/>planned")]

            Client -->|"Raw state snapshots"| Parser
            Parser -->|"Typed state"| Detector
            Detector -->|"Domain event<br/>with stable ID"| Outbox
        end

        Pomotroid -->|"WebSocket<br/>ws://127.0.0.1:1314/ws"| Client
    end

    subgraph Ubuntu["Ubuntu 24.04 VM"]
        direction LR

        subgraph Server["Pomotroid.Server - ASP.NET Core"]
            direction LR

            Api["Event ingestion API"]
            Authentication["Agent authentication"]
            Deduplication["Event deduplication"]
            Application["Application logic"]
            Workers["Background workers"]

            Api --> Authentication
            Authentication --> Deduplication
            Deduplication -->|"New event"| Application
            Application --> Workers
        end

        Database[("Persistence<br/>planned")]
        Notion["Notion integration<br/>planned"]
        Future["Future integrations<br/>Telegram and others"]

        Deduplication -->|"Store event ID"| Database
        Application -->|"Persist domain state"| Database
        Workers --> Notion
        Workers --> Future
    end

    Outbox -->|"Authenticated HTTPS<br/>at-least-once delivery<br/>2xx acknowledgement"| Api
```

Solid arrows represent runtime communication or processing. `Pomotroid.Contracts` supplies the shared event DTOs to Agent and Server as a compile-time dependency and is therefore not shown as a runtime communication level.
