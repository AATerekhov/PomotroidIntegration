using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Raw timer snapshot supplied by Pomotroid.
/// </summary>
public sealed class TimerState
{
    [JsonPropertyName("round_type")]
    public required string RoundType { get; init; }

    [JsonPropertyName("previous_round_type")]
    public required string PreviousRoundType { get; init; }

    [JsonPropertyName("elapsed_secs")]
    public required uint ElapsedSeconds { get; init; }

    [JsonPropertyName("total_secs")]
    public required uint TotalSeconds { get; init; }

    [JsonPropertyName("is_running")]
    public required bool IsRunning { get; init; }

    [JsonPropertyName("is_paused")]
    public required bool IsPaused { get; init; }

    [JsonPropertyName("work_round_number")]
    public required uint WorkRoundNumber { get; init; }

    [JsonPropertyName("work_rounds_total")]
    public required uint WorkRoundsTotal { get; init; }

    [JsonPropertyName("session_work_count")]
    public required uint SessionWorkCount { get; init; }
}
