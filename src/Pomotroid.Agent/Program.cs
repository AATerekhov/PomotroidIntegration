using Pomotroid.Agent.Services;
using Pomotroid.Agent.WebSockets;
using Serilog;

var builder = Host.CreateApplicationBuilder(args);
var pomotroidDataDirectory = builder.Configuration["POMOTROID_DATA_DIRECTORY"]
    ?? Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
        "com.splode.pomotroid",
        "agent");
var logDirectory = Path.Combine(pomotroidDataDirectory, "logs");

Directory.CreateDirectory(logDirectory);

Log.Logger = new LoggerConfiguration()
    .ReadFrom.Configuration(builder.Configuration)
    .WriteTo.File(
        path: Path.Combine(logDirectory, "pomotroid-integration-.log"),
        rollingInterval: RollingInterval.Day,
        rollOnFileSizeLimit: true,
        fileSizeLimitBytes: 10 * 1024 * 1024,
        retainedFileTimeLimit: TimeSpan.FromDays(14))
    .CreateLogger();

builder.Services.AddSerilog(Log.Logger, dispose: true);
builder.Services.AddPomotroidWebSocketClient();
builder.Services.AddPomotroidMessageListening();

var host = builder.Build();
host.Run();
