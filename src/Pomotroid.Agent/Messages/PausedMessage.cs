using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Indicates that the current timer round has been paused.
/// </summary>
public sealed class PausedMessage : PomotroidMessage
{
    [JsonPropertyName("payload")]
    public required ElapsedTimePayload Payload { get; init; }
}
