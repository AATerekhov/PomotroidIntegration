using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Indicates that Pomotroid has advanced to another timer round.
/// </summary>
public sealed class RoundChangeMessage : PomotroidMessage
{
    [JsonPropertyName("payload")]
    public required TimerState Payload { get; init; }
}
