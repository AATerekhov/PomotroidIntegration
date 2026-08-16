using Pomotroid.Agent;
using Pomotroid.Agent.WebSocketsClient;

var builder = Host.CreateApplicationBuilder(args);
builder.Services.AddPomotroidWebSocketClient();
builder.Services.AddHostedService<Worker>();

var host = builder.Build();
host.Run();
