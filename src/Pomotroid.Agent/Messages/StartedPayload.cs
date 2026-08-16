using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Timer duration supplied when a round starts.
/// </summary>
public sealed class StartedPayload
{
    [JsonPropertyName("total_secs")]
    public required uint TotalSeconds { get; init; }
}
