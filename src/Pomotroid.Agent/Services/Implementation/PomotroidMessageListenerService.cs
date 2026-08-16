using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services.MessageProcessing;
using Pomotroid.Agent.Services.TimerStateBaseline;
using Pomotroid.Agent.WebSockets;

namespace Pomotroid.Agent.Services.Implementation;

/// <summary>
/// Connects to Pomotroid and dispatches each received protocol message.
/// </summary>
public sealed class PomotroidMessageListenerService(
    IPomotroidWebSocketClient webSocketClient,
    IPomotroidMessageProcessor messageProcessor,
    ITimerStateBaseline baseline,
    ILogger<PomotroidMessageListenerService> logger) : BackgroundService
{
    private static readonly TimeSpan ReconnectDelay = TimeSpan.FromSeconds(1);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                await webSocketClient.ConnectAsync(stoppingToken);
                baseline.BeginConnection();
                await webSocketClient.SendAsync(new GetStateMessage(), stoppingToken);

                while (!stoppingToken.IsCancellationRequested)
                {
                    var message = await webSocketClient.ReceiveAsync(stoppingToken);
                    if (message is null)
                    {
                        logger.LogInformation("Pomotroid WebSocket server closed the connection.");
                        break;
                    }

                    messageProcessor.Process(message);
                }
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
            {
                break;
            }
            catch (Exception exception)
            {
                logger.LogError(exception, "Pomotroid WebSocket connection failed; retrying after a delay.");
            }
            finally
            {
                baseline.Invalidate();
                await webSocketClient.DisconnectAsync(CancellationToken.None);
            }

            if (!stoppingToken.IsCancellationRequested)
            {
                await Task.Delay(ReconnectDelay, stoppingToken);
            }
        }
    }
}
