using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services.TimerStateBaseline;
using Pomotroid.Agent.Services.TimerStateBaseline.Implementation;
using Pomotroid.Agent.Services.TimerStateValidation;
using Pomotroid.Agent.Services.TimerStateValidation.Implementation;
using Microsoft.Extensions.Logging.Abstractions;
using Xunit;

namespace Pomotroid.Agent.Tests;

public sealed class TimerStateValidatorTests
{
    private readonly TimerStateValidator _validator = new();

    [Fact]
    public void Validate_AcceptsRepresentativeState()
    {
        // Arrange
        var state = CreateValidState();

        // Act
        var result = _validator.Validate(state);

        // Assert
        Assert.True(result.IsValid);
        Assert.Same(state, result.State);
    }

    [Theory]
    [InlineData("round-type", "", 10u, 0u, 1u, 1u, true, false, "PreviousRoundTypeRequired")]
    [InlineData("round-type", " ", 10u, 0u, 1u, 1u, true, false, "PreviousRoundTypeRequired")]
    [InlineData("", "round-type", 10u, 0u, 1u, 1u, true, false, "RoundTypeRequired")]
    [InlineData("round-type", "previous", 0u, 0u, 1u, 1u, true, false, "TotalSecondsMustBePositive")]
    [InlineData("round-type", "previous", 10u, 11u, 1u, 1u, true, false, "ElapsedSecondsWithinTotal")]
    [InlineData("round-type", "previous", 10u, 0u, 2u, 1u, true, false, "WorkRoundNumberWithinTotal")]
    [InlineData("round-type", "previous", 10u, 0u, 1u, 1u, false, true, "PausedRequiresRunning")]
    public void Validate_RejectsEachInvalidInvariant(
        string roundType,
        string previousRoundType,
        uint totalSeconds,
        uint elapsedSeconds,
        uint workRoundNumber,
        uint workRoundsTotal,
        bool isRunning,
        bool isPaused,
        string failedInvariant)
    {
        // Arrange
        var state = new TimerState
        {
            RoundType = roundType,
            PreviousRoundType = previousRoundType,
            TotalSeconds = totalSeconds,
            ElapsedSeconds = elapsedSeconds,
            WorkRoundNumber = workRoundNumber,
            WorkRoundsTotal = workRoundsTotal,
            IsRunning = isRunning,
            IsPaused = isPaused,
            SessionWorkCount = 0
        };

        // Act
        var result = _validator.Validate(state);

        // Assert
        Assert.False(result.IsValid);
        Assert.Equal(failedInvariant, result.FailedInvariant);
    }

    [Fact]
    public void Validate_RejectsPausedStateWhenTimerIsNotRunning()
    {
        // Arrange
        var state = new TimerState
        {
            RoundType = "work",
            PreviousRoundType = "work",
            TotalSeconds = 1500,
            ElapsedSeconds = 30,
            IsRunning = false,
            IsPaused = true,
            WorkRoundNumber = 1,
            WorkRoundsTotal = 4,
            SessionWorkCount = 0
        };

        // Act
        var result = _validator.Validate(state);

        // Assert
        Assert.False(result.IsValid);
        Assert.Equal("PausedRequiresRunning", result.FailedInvariant);
    }

    [Fact]
    public void Handle_RejectedStateLeavesPriorBaselineUnchanged()
    {
        // Arrange
        var baseline = new TimerStateBaseline();
        baseline.BeginConnection();
        var initial = CreateValidState();
        Assert.True(baseline.TryAccept(initial));
        var handler = new StateMessageHandler(_validator, baseline, NullLogger<StateMessageHandler>.Instance);

        // Act
        var result = handler.Handle(new StateMessage
        {
            Payload = new TimerState
            {
                RoundType = "work",
                PreviousRoundType = "work",
                TotalSeconds = 0,
                ElapsedSeconds = 0,
                IsRunning = true,
                IsPaused = false,
                WorkRoundNumber = 1,
                WorkRoundsTotal = 4,
                SessionWorkCount = 0
            }
        });

        // Assert
        Assert.False(result.IsValid);
        Assert.Same(initial, baseline.Current);
        Assert.True(baseline.IsSynchronized);
    }

    private static TimerState CreateValidState() => new()
    {
        RoundType = "work",
        PreviousRoundType = "work",
        TotalSeconds = 1500,
        ElapsedSeconds = 30,
        IsRunning = true,
        IsPaused = false,
        WorkRoundNumber = 1,
        WorkRoundsTotal = 4,
        SessionWorkCount = 0
    };
}
