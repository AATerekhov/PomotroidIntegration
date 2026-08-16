using Microsoft.Extensions.DependencyInjection;
using Pomotroid.Agent.WebSocketsClient.Implementations;

namespace Pomotroid.Agent.WebSocketsClient;

public static class ServiceCollectionExtensions
{
    public static IServiceCollection AddPomotroidWebSocketClient(this IServiceCollection services)
    {
        services.AddSingleton<IPomotroidWebSocketClient, PomotroidWebSocketClient>();

        return services;
    }
}
