using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services.MessageProcessing;
using Pomotroid.Agent.WebSockets;

namespace Pomotroid.Agent.Services;

/// <summary>
/// Connects to Pomotroid and dispatches each received protocol message.
/// </summary>
public sealed class PomotroidMessageListenerService(
    IPomotroidWebSocketClient webSocketClient,
    IPomotroidMessageProcessor messageProcessor,
    ILogger<PomotroidMessageListenerService> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        try
        {
            await webSocketClient.ConnectAsync(stoppingToken);
            await webSocketClient.SendAsync(new GetStateMessage(), stoppingToken);

            while (!stoppingToken.IsCancellationRequested)
            {
                var message = await webSocketClient.ReceiveAsync(stoppingToken);
                if (message is null)
                {
                    logger.LogInformation("Pomotroid WebSocket server closed the connection.");
                    return;
                }

                messageProcessor.Process(message);
            }
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
        }
        catch (Exception exception)
        {
            logger.LogError(exception, "Pomotroid message listener stopped because of a WebSocket error.");
        }
        finally
        {
            await webSocketClient.DisconnectAsync(CancellationToken.None);
        }
    }
}
