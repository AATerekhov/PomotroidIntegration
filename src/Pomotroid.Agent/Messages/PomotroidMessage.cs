using System.Text.Json.Serialization;

namespace Pomotroid.Agent.Messages;

/// <summary>
/// Base type for messages exchanged with the Pomotroid WebSocket server.
/// </summary>
[JsonPolymorphic(TypeDiscriminatorPropertyName = "type")]
[JsonDerivedType(typeof(GetStateMessage), "getState")]
[JsonDerivedType(typeof(StateMessage), "state")]
[JsonDerivedType(typeof(StartedMessage), "started")]
[JsonDerivedType(typeof(RoundChangeMessage), "roundChange")]
[JsonDerivedType(typeof(PausedMessage), "paused")]
[JsonDerivedType(typeof(ResumedMessage), "resumed")]
[JsonDerivedType(typeof(ResetMessage), "reset")]
[JsonDerivedType(typeof(ErrorMessage), "error")]
public abstract class PomotroidMessage;
