using Pomotroid.Agent.Messages;

namespace Pomotroid.Agent.Services.TimerStateBaseline;

public interface ITimerStateBaseline
{
    TimerState? Current { get; }

    bool IsSynchronized { get; }

    void BeginConnection();

    bool TryAccept(TimerState state);

    void Invalidate();
}
