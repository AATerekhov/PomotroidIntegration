using Microsoft.Extensions.DependencyInjection;
using Pomotroid.Agent.Services.Implementation;
using Pomotroid.Agent.Services.MessageProcessing;
using Pomotroid.Agent.Services.MessageProcessing.Implementation;
using Pomotroid.Agent.Services.TimerStateBaseline;
using Pomotroid.Agent.Services.TimerStateBaseline.Implementation;
using Pomotroid.Agent.Services.TimerStateValidation;
using Pomotroid.Agent.Services.TimerStateValidation.Implementation;
using TimerStateBaselineImplementation = Pomotroid.Agent.Services.TimerStateBaseline.Implementation.TimerStateBaseline;

namespace Pomotroid.Agent.Services;

public static class ServiceCollectionExtensions
{
    public static IServiceCollection AddPomotroidMessageListening(this IServiceCollection services)
    {
        services.AddSingleton<ITimerStateValidator, TimerStateValidator>();
        services.AddSingleton<ITimerStateBaseline, TimerStateBaselineImplementation>();
        services.AddSingleton<IStateMessageHandler, StateMessageHandler>();
        services.AddSingleton<IPomotroidMessageProcessor, PomotroidMessageProcessor>();
        services.AddHostedService<PomotroidMessageListenerService>();

        return services;
    }
}
