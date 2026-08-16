using Pomotroid.Agent.Services;
using Pomotroid.Agent.WebSockets;

var builder = Host.CreateApplicationBuilder(args);
builder.Services.AddPomotroidWebSocketClient();
builder.Services.AddPomotroidMessageListening();

var host = builder.Build();
host.Run();
