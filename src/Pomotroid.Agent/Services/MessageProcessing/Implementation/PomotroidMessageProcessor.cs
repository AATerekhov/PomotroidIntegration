using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services.MessageProcessing;

namespace Pomotroid.Agent.Services.MessageProcessing.Implementation;

/// <summary>
/// Dispatches Pomotroid protocol messages by their concrete type.
/// </summary>
public sealed class PomotroidMessageProcessor(ILogger<PomotroidMessageProcessor> logger)
    : IPomotroidMessageProcessor
{
    public void Process(PomotroidMessage message)
    {
        ArgumentNullException.ThrowIfNull(message);

        Action handler = message switch
        {
            StateMessage state => () =>
            {
                logger.LogDebug(
                    "Received Pomotroid state: round {RoundType}, elapsed {ElapsedSeconds} seconds.",
                    state.Payload.RoundType,
                    state.Payload.ElapsedSeconds);
            },
            StartedMessage started => () =>
            {
                logger.LogDebug(
                    "Received Pomotroid round start with duration {TotalSeconds} seconds.",
                    started.Payload.TotalSeconds);
            },
            RoundChangeMessage roundChange => () =>
            {
                logger.LogDebug(
                    "Received Pomotroid round change to {RoundType}.",
                    roundChange.Payload.RoundType);
            },
            PausedMessage paused => () =>
            {
                logger.LogDebug(
                    "Received Pomotroid pause at {ElapsedSeconds} elapsed seconds.",
                    paused.Payload.ElapsedSeconds);
            },
            ResumedMessage resumed => () =>
            {
                logger.LogDebug(
                    "Received Pomotroid resume at {ElapsedSeconds} elapsed seconds.",
                    resumed.Payload.ElapsedSeconds);
            },
            ResetMessage => () =>
            {
                logger.LogDebug("Received Pomotroid reset.");
            },
            ErrorMessage error => () =>
            {
                logger.LogWarning("Pomotroid reported a protocol error: {ErrorMessage}", error.Message);
            },
            GetStateMessage => () =>
            {
                logger.LogDebug("Received a Pomotroid state request.");
            },
            _ => () => throw new NotSupportedException(
                $"Unsupported Pomotroid message type: {message.GetType().Name}.")
        };

        handler();
    }
}
