using Microsoft.Extensions.DependencyInjection;
using Pomotroid.Agent.Services.MessageProcessing;
using Pomotroid.Agent.Services.MessageProcessing.Implementation;

namespace Pomotroid.Agent.Services;

public static class ServiceCollectionExtensions
{
    public static IServiceCollection AddPomotroidMessageListening(this IServiceCollection services)
    {
        services.AddSingleton<IPomotroidMessageProcessor, PomotroidMessageProcessor>();
        services.AddHostedService<PomotroidMessageListenerService>();

        return services;
    }
}
