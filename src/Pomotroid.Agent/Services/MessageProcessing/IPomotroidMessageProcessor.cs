using Pomotroid.Agent.Messages;

namespace Pomotroid.Agent.Services.MessageProcessing;

/// <summary>
/// Performs type-specific processing of messages received from Pomotroid.
/// </summary>
public interface IPomotroidMessageProcessor
{
    void Process(PomotroidMessage message);
}
