using Microsoft.Extensions.DependencyInjection;
using Pomotroid.Agent.WebSockets.Implementation;

namespace Pomotroid.Agent.WebSockets;

public static class ServiceCollectionExtensions
{
    public static IServiceCollection AddPomotroidWebSocketClient(this IServiceCollection services)
    {
        services.AddSingleton<IPomotroidWebSocketClient, PomotroidWebSocketClient>();

        return services;
    }
}
