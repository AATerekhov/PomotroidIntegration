using Pomotroid.Agent.Messages;

namespace Pomotroid.Agent.Services.TimerStateValidation;

public interface ITimerStateValidator
{
    TimerStateValidationResult Validate(TimerState state);
}
