using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;

public static class NativeWebViewHost
{
    private const string LoadingHtml = "<html><head><meta charset='utf-8'></head><body style='margin:0;font-family:Microsoft YaHei UI;background:#F3F6FA;color:#334155'><div style='height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px'><div style='width:34px;height:34px;border:4px solid #DBEAFE;border-top-color:#2563EB;border-radius:50%'></div><div style='font-size:16px;font-weight:600'>DataPilot</div><div style='font-size:13px;color:#64748B'>正在启动本地服务…</div></div></body></html>";

    public static int Run(Task<Tuple<int, string>> readyTask, string iconPath, string userDataFolder, string title)
    {
        using (Form form = new Form())
        {
            form.Text = title;
            form.WindowState = FormWindowState.Maximized;
            form.MinimumSize = new Size(900, 600);
            form.StartPosition = FormStartPosition.CenterScreen;
            form.BackColor = Color.FromArgb(243, 246, 250);
            try
            {
                form.Icon = Icon.ExtractAssociatedIcon(iconPath);
            }
            catch
            {
            }

            using (WebView2 webView = new WebView2())
            {
                webView.Dock = DockStyle.Fill;
                webView.DefaultBackgroundColor = form.BackColor;
                webView.CreationProperties = new CoreWebView2CreationProperties
                {
                    UserDataFolder = userDataFolder,
                    IsInPrivateModeEnabled = false
                };
                webView.CoreWebView2InitializationCompleted += async (sender, args) =>
                {
                    if (!args.IsSuccess)
                    {
                        MessageBox.Show(
                            "WebView2 初始化失败：" + (args.InitializationException == null ? "未知错误" : args.InitializationException.Message),
                            "DataPilot",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Error);
                        form.Close();
                        return;
                    }

                    try
                    {
                        webView.CoreWebView2.Settings.AreDevToolsEnabled = false;
                        webView.CoreWebView2.Settings.AreDefaultContextMenusEnabled = true;
                        webView.CoreWebView2.WebMessageReceived += (sender2, args2) =>
                        {
                            try
                            {
                                string message = args2.TryGetWebMessageAsString();
                                if (message != null && message.Contains("datapilot-theme"))
                                    ApplyNativeTheme(form, webView, message.Replace(" ", "").Contains("\"dark\":true"));
                            }
                            catch
                            {
                            }
                        };
                        webView.CoreWebView2.NavigateToString(LoadingHtml);
                        Tuple<int, string> ready = await readyTask;
                        if (form.IsDisposed)
                            return;
                        string script = "window.DATAPILOT_NATIVE=true;window.DATAPILOT_TOKEN=" + QuoteJavaScriptString(ready.Item2) + ";";
                        await webView.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(script);
                        webView.CoreWebView2.Navigate("http://127.0.0.1:" + ready.Item1 + "/?desktop=1");
                    }
                    catch (Exception ex)
                    {
                        MessageBox.Show("DataPilot 启动失败：" + ex.Message, "DataPilot", MessageBoxButtons.OK, MessageBoxIcon.Error);
                        form.Close();
                    }
                };
                webView.NavigationCompleted += (sender, args) =>
                {
                    if (!args.IsSuccess)
                    {
                        string escaped = args.WebErrorStatus.ToString();
                        webView.CoreWebView2.NavigateToString(
                            "<html><body style='font-family:Microsoft YaHei UI;background:#F3F6FA;color:#334155;padding:40px'>" +
                            "<h2>DataPilot 页面加载失败</h2><p>" + escaped + "</p></body></html>");
                    }
                };

                form.Controls.Add(webView);
                string themeFile = Path.Combine(Path.GetDirectoryName(iconPath) ?? "", "ui-theme.json");
                bool lastDark = ReadThemeDark(themeFile);
                ApplyNativeTheme(form, webView, lastDark);
                var themeTimer = new System.Windows.Forms.Timer { Interval = 400 };
                themeTimer.Tick += (s, e) =>
                {
                    bool dark = ReadThemeDark(themeFile);
                    if (dark != lastDark)
                    {
                        lastDark = dark;
                        ApplyNativeTheme(form, webView, dark);
                    }
                };
                form.FormClosed += (s, e) => themeTimer.Stop();
                themeTimer.Start();
                form.Load += async (sender, args) =>
                {
                    try
                    {
                        await webView.EnsureCoreWebView2Async();
                    }
                    catch (Exception ex)
                    {
                        MessageBox.Show("无法启动 WebView2：" + ex.Message, "DataPilot", MessageBoxButtons.OK, MessageBoxIcon.Error);
                        form.Close();
                    }
                };

                Application.Run(form);
            }
        }
        return 0;
    }

    private static bool ReadThemeDark(string path)
    {
        try
        {
            if (!File.Exists(path)) return false;
            return File.ReadAllText(path).Replace(" ", "").Contains("\"dark\":true");
        }
        catch
        {
            return false;
        }
    }

    private static void ApplyNativeTheme(Form form, WebView2 webView, bool dark)
    {
        Color back = dark ? Color.FromArgb(15, 23, 42) : Color.FromArgb(243, 246, 250);
        form.BackColor = back;
        webView.DefaultBackgroundColor = back;
        int useDark = dark ? 1 : 0;
        DwmSetWindowAttribute(form.Handle, DWMWA_USE_IMMERSIVE_DARK_MODE, ref useDark, sizeof(int));
        int caption = dark ? 0x003B291E : 0x00FFFFFF;
        int captionText = dark ? 0x00EBE7E5 : 0x0037291F;
        int border = dark ? 0x00554133 : 0x00E9DED8;
        DwmSetWindowAttribute(form.Handle, DWMWA_CAPTION_COLOR, ref caption, sizeof(int));
        DwmSetWindowAttribute(form.Handle, DWMWA_TEXT_COLOR, ref captionText, sizeof(int));
        DwmSetWindowAttribute(form.Handle, DWMWA_BORDER_COLOR, ref border, sizeof(int));
    }

    private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
    private const int DWMWA_BORDER_COLOR = 34;
    private const int DWMWA_CAPTION_COLOR = 35;
    private const int DWMWA_TEXT_COLOR = 36;

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);

    private static string QuoteJavaScriptString(string value)
    {
        StringBuilder result = new StringBuilder();
        result.Append('\'');
        foreach (char c in value ?? string.Empty)
        {
            switch (c)
            {
                case '\\': result.Append("\\\\"); break;
                case '\'': result.Append("\\'"); break;
                case '\r': result.Append("\\r"); break;
                case '\n': result.Append("\\n"); break;
                default: result.Append(c); break;
            }
        }
        result.Append('\'');
        return result.ToString();
    }
}
