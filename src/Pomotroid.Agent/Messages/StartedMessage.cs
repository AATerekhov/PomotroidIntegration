using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Indicates that the current timer round has started.
/// </summary>
public sealed class StartedMessage : PomotroidMessage
{
    [JsonPropertyName("payload")]
    public required StartedPayload Payload { get; init; }
}
