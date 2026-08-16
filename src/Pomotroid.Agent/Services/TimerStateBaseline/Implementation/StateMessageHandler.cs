using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services.TimerStateBaseline;
using Pomotroid.Agent.Services.TimerStateValidation;

namespace Pomotroid.Agent.Services.TimerStateBaseline.Implementation;

public sealed class StateMessageHandler(
    ITimerStateValidator validator,
    ITimerStateBaseline baseline,
    ILogger<StateMessageHandler> logger) : IStateMessageHandler
{
    public TimerStateValidationResult Handle(StateMessage message)
    {
        ArgumentNullException.ThrowIfNull(message);

        var result = validator.Validate(message.Payload);
        if (!result.IsValid)
        {
            logger.LogWarning("Rejected Pomotroid timer state because invariant {Invariant} failed.", result.FailedInvariant);
            return result;
        }

        if (!baseline.TryAccept(result.State!))
        {
            logger.LogWarning("Rejected Pomotroid timer state because no active connection baseline exists.");
            return TimerStateValidationResult.Rejected("NoActiveConnection");
        }

        return result;
    }
}
