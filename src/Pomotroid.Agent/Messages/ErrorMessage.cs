using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Describes a protocol error reported by Pomotroid.
/// </summary>
public sealed class ErrorMessage : PomotroidMessage
{
    [JsonPropertyName("message")]
    public required string Message { get; init; }
}
