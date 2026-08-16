using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services.TimerStateBaseline;

namespace Pomotroid.Agent.Services.TimerStateBaseline.Implementation;

public sealed class TimerStateBaseline : ITimerStateBaseline
{
    private readonly object _sync = new();
    private TimerState? _current;
    private bool _connectionActive;
    private bool _isSynchronized;

    public TimerState? Current
    {
        get { lock (_sync) { return _current; } }
    }

    public bool IsSynchronized
    {
        get { lock (_sync) { return _isSynchronized; } }
    }

    public void BeginConnection()
    {
        lock (_sync)
        {
            _connectionActive = true;
            _isSynchronized = false;
        }
    }

    public bool TryAccept(TimerState state)
    {
        ArgumentNullException.ThrowIfNull(state);

        lock (_sync)
        {
            if (!_connectionActive)
            {
                return false;
            }

            _current = state;
            _isSynchronized = true;
            return true;
        }
    }

    public void Invalidate()
    {
        lock (_sync)
        {
            _connectionActive = false;
            _isSynchronized = false;
        }
    }
}
