using System.Diagnostics;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Markup.Xaml.MarkupExtensions;
using AutoCard.Toolbox;

namespace Example.MediaAudit;

/// <summary>第三方 AutoCard 工具箱扩展入口示例。</summary>
public sealed class MediaAuditTool : IToolboxTool, IToolboxLocalizationAware
{
    private IToolboxLocalization _strings = ToolboxLocalizationFile.Empty;

    public string Id => "org.example.media-audit";
    public string Title => _strings.Get("Title");
    public string Description => _strings.Get("Description");
    public string Glyph => "\uE946";
    public int Order => 100;

    public void AttachLocalization(IToolboxLocalization localization)
        => _strings = localization ?? ToolboxLocalizationFile.Empty;

    public Control CreateView(IToolboxHost host)
        => new MediaAuditView(host, _strings);
}

/// <summary>只读媒体检查视图示例：展示主题绑定、宿主进程启动与生命周期取消。</summary>
public sealed class MediaAuditView : UserControl, IToolboxToolLifecycle, IDisposable
{
    private readonly IToolboxHost _host;
    private readonly IToolboxLocalization _strings;
    private readonly TextBlock _output = new() { TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    private CancellationTokenSource? _cts;
    private bool _running;

    public bool HasActiveTask => _running;

    public MediaAuditView(IToolboxHost host, IToolboxLocalization strings)
    {
        _host = host;
        _strings = strings;
        var pickButton = new Button { Content = _strings.Get("PickFile") };
        pickButton.Classes.Add("action-start");
        pickButton.Click += async (_, _) => await InspectAsync();

        var card = new Border
        {
            Padding = new Thickness(16),
            CornerRadius = new CornerRadius(8),
            BorderThickness = new Thickness(1),
            Child = new StackPanel
            {
                Spacing = 12,
                Children = { pickButton, _output }
            }
        };
        card.Bind(Border.BackgroundProperty, new DynamicResourceExtension("CardBackgroundFillColorDefaultBrush"));
        card.Bind(Border.BorderBrushProperty, new DynamicResourceExtension("CardStrokeColorDefaultBrush"));
        Content = card;
    }

    private async Task InspectAsync()
    {
        if (_running) return;
        var files = await _host.PickInputPathsAsync(folders: false, title: _strings.Get("PickFile"));
        if (files.Count == 0) return;

        var ffprobe = _host.FindBundledExecutable("ffprobe");
        if (ffprobe is null) { _output.Text = _strings.Get("MissingFfprobe"); return; }

        _running = true;
        _cts?.Dispose();
        _cts = new CancellationTokenSource();
        var ct = _cts.Token;
        try
        {
            var psi = new ProcessStartInfo(ffprobe)
            {
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true
            };
            foreach (var arg in new[] { "-v", "error", "-show_format", "-of", "default=noprint_wrappers=1", files[0] })
                psi.ArgumentList.Add(arg);

            using var process = new Process { StartInfo = psi };
            await _host.StartBundledProcessAsync(process, ct);
            var text = await process.StandardOutput.ReadToEndAsync(ct);
            await process.WaitForExitAsync(ct);
            _output.Text = text;
            _host.WriteLog("Info", $"Inspected {Path.GetFileName(files[0])}");
        }
        catch (OperationCanceledException)
        {
            _output.Text = _strings.Get("Canceled");
        }
        finally
        {
            _running = false;
        }
    }

    public async Task CancelActiveTaskAsync(CancellationToken ct = default)
    {
        if (_cts is not null)
            await _cts.CancelAsync();
    }

    public void Dispose()
    {
        _cts?.Cancel();
        _cts?.Dispose();
        _cts = null;
    }
}
