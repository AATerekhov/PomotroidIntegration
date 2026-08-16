using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Indicates that the paused timer round has resumed.
/// </summary>
public sealed class ResumedMessage : PomotroidMessage
{
    [JsonPropertyName("payload")]
    public required ElapsedTimePayload Payload { get; init; }
}
