using Pomotroid.Agent.Messages;

namespace Pomotroid.Agent.WebSocketsClient;

/// <summary>
/// Exchanges typed messages with the local Pomotroid WebSocket server.
/// </summary>
public interface IPomotroidWebSocketClient : IDisposable
{
    bool IsConnected { get; }

    Task ConnectAsync(CancellationToken cancellationToken);

    Task SendAsync(PomotroidMessage message, CancellationToken cancellationToken);

    Task<PomotroidMessage?> ReceiveAsync(CancellationToken cancellationToken);

    Task DisconnectAsync(CancellationToken cancellationToken);
}
