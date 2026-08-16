using Pomotroid.Agent.Messages;

namespace Pomotroid.Agent.Services.TimerStateValidation;

public sealed record TimerStateValidationResult(TimerState? State, string? FailedInvariant)
{
    public bool IsValid => State is not null;

    public static TimerStateValidationResult Accepted(TimerState state) => new(state, null);

    public static TimerStateValidationResult Rejected(string failedInvariant) => new(null, failedInvariant);
}
