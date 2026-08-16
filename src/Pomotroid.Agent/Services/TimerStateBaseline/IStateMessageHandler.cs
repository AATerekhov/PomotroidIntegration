using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services.TimerStateValidation;

namespace Pomotroid.Agent.Services.TimerStateBaseline;

public interface IStateMessageHandler
{
    TimerStateValidationResult Handle(StateMessage message);
}
