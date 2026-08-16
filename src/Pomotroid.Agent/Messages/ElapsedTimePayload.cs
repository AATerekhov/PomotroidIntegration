using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Elapsed timer duration supplied when a round is paused or resumed.
/// </summary>
public sealed class ElapsedTimePayload
{
    [JsonPropertyName("elapsed_secs")]
    public required uint ElapsedSeconds { get; init; }
}
