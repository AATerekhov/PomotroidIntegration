using System.Net.WebSockets;
using System.Text.Json;
using Microsoft.Extensions.Configuration;
using Pomotroid.Agent.Messages;

namespace Pomotroid.Agent.WebSockets.Implementation;

public sealed class PomotroidWebSocketClient : IPomotroidWebSocketClient
{
    private const string EndpointConfigurationKey = "POMOTROID_WEBSOCKET_ENDPOINT";
    private static readonly JsonSerializerOptions SerializerOptions = new(JsonSerializerDefaults.Web);
    private readonly SemaphoreSlim _connectionLock = new(1, 1);
    private readonly SemaphoreSlim _sendLock = new(1, 1);
    private readonly SemaphoreSlim _receiveLock = new(1, 1);
    private readonly Uri _endpoint;
    private ClientWebSocket? _webSocket;
    private bool _disposed;

    public PomotroidWebSocketClient(IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(configuration);

        _endpoint = new Uri(
            configuration[EndpointConfigurationKey]
                ?? throw new InvalidOperationException($"Configuration value '{EndpointConfigurationKey}' is required."));
    }

    public bool IsConnected => _webSocket?.State == WebSocketState.Open;

    public async Task ConnectAsync(CancellationToken cancellationToken)
    {
        ObjectDisposedException.ThrowIf(_disposed, this);

        await _connectionLock.WaitAsync(cancellationToken);
        try
        {
            if (IsConnected)
            {
                return;
            }

            _webSocket?.Dispose();
            var webSocket = new ClientWebSocket();

            try
            {
                await webSocket.ConnectAsync(_endpoint, cancellationToken);
                _webSocket = webSocket;
            }
            catch
            {
                webSocket.Dispose();
                throw;
            }
        }
        finally
        {
            _connectionLock.Release();
        }
    }

    public async Task SendAsync(PomotroidMessage message, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(message);
        ObjectDisposedException.ThrowIf(_disposed, this);

        var payload = JsonSerializer.SerializeToUtf8Bytes(message, SerializerOptions);

        await _sendLock.WaitAsync(cancellationToken);
        try
        {
            await GetConnectedWebSocket().SendAsync(
                payload,
                WebSocketMessageType.Text,
                endOfMessage: true,
                cancellationToken);
        }
        finally
        {
            _sendLock.Release();
        }
    }

    public async Task<PomotroidMessage?> ReceiveAsync(CancellationToken cancellationToken)
    {
        ObjectDisposedException.ThrowIf(_disposed, this);

        await _receiveLock.WaitAsync(cancellationToken);
        try
        {
            return await ReceiveMessageAsync(GetConnectedWebSocket(), cancellationToken);
        }
        finally
        {
            _receiveLock.Release();
        }
    }

    public async Task DisconnectAsync(CancellationToken cancellationToken)
    {
        ObjectDisposedException.ThrowIf(_disposed, this);

        await _connectionLock.WaitAsync(cancellationToken);
        try
        {
            var webSocket = _webSocket;
            _webSocket = null;
            await DisconnectAsync(webSocket, cancellationToken);
        }
        finally
        {
            _connectionLock.Release();
        }
    }

    private static async Task DisconnectAsync(ClientWebSocket? webSocket, CancellationToken cancellationToken)
    {
        if (webSocket is null)
        {
            return;
        }

        try
        {
            if (webSocket.State is WebSocketState.Open or WebSocketState.CloseReceived)
            {
                await webSocket.CloseAsync(WebSocketCloseStatus.NormalClosure, null, cancellationToken);
            }
        }
        finally
        {
            webSocket.Dispose();
        }
    }

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        _webSocket?.Dispose();
        _connectionLock.Dispose();
        _sendLock.Dispose();
        _receiveLock.Dispose();
    }

    private static async Task<PomotroidMessage?> ReceiveMessageAsync(
        ClientWebSocket webSocket,
        CancellationToken cancellationToken)
    {
        using var payload = await ReceivePayloadAsync(webSocket, cancellationToken);
        return payload is null
            ? null
            : await DeserializeAsync(payload, cancellationToken);
    }

    private static async Task<MemoryStream?> ReceivePayloadAsync(
        ClientWebSocket webSocket,
        CancellationToken cancellationToken)
    {
        var buffer = new byte[4096];
        var payload = new MemoryStream();
        WebSocketReceiveResult result;

        do
        {
            result = await webSocket.ReceiveAsync(new ArraySegment<byte>(buffer), cancellationToken);
            if (result.MessageType == WebSocketMessageType.Close)
            {
                payload.Dispose();
                return null;
            }

            if (result.MessageType != WebSocketMessageType.Text)
            {
                payload.Dispose();
                throw new WebSocketException(WebSocketError.UnsupportedProtocol);
            }

            await payload.WriteAsync(buffer.AsMemory(0, result.Count), cancellationToken);
        }
        while (!result.EndOfMessage);

        payload.Position = 0;
        return payload;
    }

    private static Task<PomotroidMessage?> DeserializeAsync(Stream payload, CancellationToken cancellationToken) =>
        JsonSerializer.DeserializeAsync<PomotroidMessage>(payload, SerializerOptions, cancellationToken).AsTask();

    private ClientWebSocket GetConnectedWebSocket()
    {
        var webSocket = _webSocket;
        return webSocket?.State == WebSocketState.Open
            ? webSocket
            : throw new InvalidOperationException("The Pomotroid WebSocket client is not connected.");
    }
}
