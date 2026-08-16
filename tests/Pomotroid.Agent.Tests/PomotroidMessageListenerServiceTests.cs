using Pomotroid.Agent.Messages;
using Pomotroid.Agent.Services;
using Pomotroid.Agent.Services.Implementation;
using Pomotroid.Agent.Services.MessageProcessing.Implementation;
using Pomotroid.Agent.Services.TimerStateBaseline;
using Pomotroid.Agent.Services.TimerStateBaseline.Implementation;
using Pomotroid.Agent.Services.TimerStateValidation;
using Pomotroid.Agent.Services.TimerStateValidation.Implementation;
using Pomotroid.Agent.WebSockets;
using Microsoft.Extensions.Logging.Abstractions;
using Xunit;

namespace Pomotroid.Agent.Tests;

public sealed class PomotroidMessageListenerServiceTests
{
    [Fact]
    public async Task StartAsync_RequestsAndAcceptsBaseline_ThenInvalidatesOnStop()
    {
        // Arrange
        var client = new FakeWebSocketClient(new StateMessage { Payload = CreateValidState() });
        var baseline = new TimerStateBaseline();
        var handler = new StateMessageHandler(
            new TimerStateValidator(),
            baseline,
            NullLogger<StateMessageHandler>.Instance);
        var processor = new PomotroidMessageProcessor(
            handler,
            NullLogger<PomotroidMessageProcessor>.Instance);
        var service = new PomotroidMessageListenerService(
            client,
            processor,
            baseline,
            NullLogger<PomotroidMessageListenerService>.Instance);

        // Act
        await service.StartAsync(CancellationToken.None);
        await client.GetStateSent.Task.WaitAsync(TimeSpan.FromSeconds(2));
        await WaitUntilAsync(() => baseline.IsSynchronized);

        // Assert
        Assert.Equal(1, client.ConnectCount);
        Assert.Single(client.SentMessages);
        Assert.IsType<GetStateMessage>(client.SentMessages[0]);
        Assert.NotNull(baseline.Current);

        // Act
        await service.StopAsync(CancellationToken.None);

        // Assert
        Assert.False(baseline.IsSynchronized);
        Assert.Equal(1, client.DisconnectCount);
    }

    [Fact]
    public async Task DisconnectAndReconnect_LeavesPriorBaselineUnsynchronizedUntilNewStateArrives()
    {
        // Arrange
        var client = new FakeWebSocketClient(null);
        var baseline = new TimerStateBaseline();
        baseline.BeginConnection();
        var priorState = CreateValidState();
        Assert.True(baseline.TryAccept(priorState));
        baseline.Invalidate();
        var handler = new StateMessageHandler(new TimerStateValidator(), baseline, NullLogger<StateMessageHandler>.Instance);
        var service = new PomotroidMessageListenerService(
            client,
            new PomotroidMessageProcessor(handler, NullLogger<PomotroidMessageProcessor>.Instance),
            baseline,
            NullLogger<PomotroidMessageListenerService>.Instance);

        // Act
        await service.StartAsync(CancellationToken.None);
        await WaitUntilAsync(() => client.ConnectCount >= 2);

        // Assert
        Assert.Same(priorState, baseline.Current);
        Assert.False(baseline.IsSynchronized);

        // Act
        await service.StopAsync(CancellationToken.None);

        // Assert
        Assert.False(baseline.IsSynchronized);
    }

    private static async Task WaitUntilAsync(Func<bool> condition)
    {
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(2));
        while (!condition())
        {
            await Task.Delay(10, timeout.Token);
        }
    }

    private static TimerState CreateValidState() => new()
    {
        RoundType = "work",
        PreviousRoundType = "work",
        TotalSeconds = 1500,
        ElapsedSeconds = 30,
        IsRunning = true,
        IsPaused = false,
        WorkRoundNumber = 1,
        WorkRoundsTotal = 4,
        SessionWorkCount = 0
    };

    private sealed class FakeWebSocketClient(PomotroidMessage? firstMessage) : IPomotroidWebSocketClient
    {
        private int _hasReturnedFirstMessage;

        public List<PomotroidMessage> SentMessages { get; } = [];
        public TaskCompletionSource<bool> GetStateSent { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public int ConnectCount { get; private set; }
        public int DisconnectCount { get; private set; }
        public bool IsConnected { get; private set; }

        public Task ConnectAsync(CancellationToken cancellationToken)
        {
            ConnectCount++;
            IsConnected = true;
            return Task.CompletedTask;
        }

        public Task SendAsync(PomotroidMessage message, CancellationToken cancellationToken)
        {
            SentMessages.Add(message);
            if (message is GetStateMessage)
            {
                GetStateSent.TrySetResult(true);
            }

            return Task.CompletedTask;
        }

        public async Task<PomotroidMessage?> ReceiveAsync(CancellationToken cancellationToken)
        {
            if (Interlocked.Exchange(ref _hasReturnedFirstMessage, 1) == 0)
            {
                return firstMessage;
            }

            await Task.Delay(Timeout.InfiniteTimeSpan, cancellationToken);
            return null;
        }

        public Task DisconnectAsync(CancellationToken cancellationToken)
        {
            DisconnectCount++;
            IsConnected = false;
            return Task.CompletedTask;
        }

        public void Dispose()
        {
        }
    }
}
