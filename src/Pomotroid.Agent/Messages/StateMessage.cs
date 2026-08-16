using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Contains the current timer state returned in response to a state request.
/// </summary>
public sealed class StateMessage : PomotroidMessage
{
    [JsonPropertyName("payload")]
    public required TimerState Payload { get; init; }
}
