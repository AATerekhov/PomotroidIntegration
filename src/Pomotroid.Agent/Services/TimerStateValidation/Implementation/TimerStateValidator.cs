using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services.TimerStateValidation;

namespace Pomotroid.Agent.Services.TimerStateValidation.Implementation;

public sealed class TimerStateValidator : ITimerStateValidator
{
    public TimerStateValidationResult Validate(TimerState state)
    {
        ArgumentNullException.ThrowIfNull(state);

        if (string.IsNullOrWhiteSpace(state.RoundType))
        {
            return TimerStateValidationResult.Rejected("RoundTypeRequired");
        }

        if (string.IsNullOrWhiteSpace(state.PreviousRoundType))
        {
            return TimerStateValidationResult.Rejected("PreviousRoundTypeRequired");
        }

        if (state.TotalSeconds == 0)
        {
            return TimerStateValidationResult.Rejected("TotalSecondsMustBePositive");
        }

        if (state.ElapsedSeconds > state.TotalSeconds)
        {
            return TimerStateValidationResult.Rejected("ElapsedSecondsWithinTotal");
        }

        if (state.WorkRoundNumber > state.WorkRoundsTotal)
        {
            return TimerStateValidationResult.Rejected("WorkRoundNumberWithinTotal");
        }

        if (state.IsPaused && !state.IsRunning)
        {
            return TimerStateValidationResult.Rejected("PausedRequiresRunning");
        }

        return TimerStateValidationResult.Accepted(state);
    }
}
