using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

internal static class CacheLauncher
{
    private const string PayloadResource = "DataPilotCache.payload.zip";
    private const string KeyResource = "DataPilotCache.key.txt";
    private const string NativeHostResource = "DataPilotCache.native_host.dll";
    private const string WebView2CoreResource = "DataPilotCache.webview2.core.dll";
    private const string WebView2WinFormsResource = "DataPilotCache.webview2.winforms.dll";
    private const string WebView2LoaderResource = "DataPilotCache.webview2.loader.dll";
    private const string GuiMutexName = "Local\\db-auto-router-datasource-manager-webui-v1";
    private const string GuiWindowTitle = "DataPilot · MCP 数据源控制台";
    private static IntPtr _guiMutexHandle;

    [STAThread]
    private static int Main(string[] args)
    {
        bool mcpMode = Array.IndexOf(args, "--mcp") >= 0;
        bool legacyGui = Array.IndexOf(args, "--legacy") >= 0;
        if (!mcpMode)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
        }
        try
        {
            string launcher = Assembly.GetExecutingAssembly().Location;
            string originalDir = Path.GetDirectoryName(launcher);
            string key = ReadResource(KeyResource).Trim();
            ValidateKey(key);

            if (!mcpMode && !legacyGui && !ClaimGuiInstance())
                return 0;

            string cacheRoot = GetCacheRoot();
            string cacheDir = Path.Combine(cacheRoot, key);
            Form splash = null;
            try
            {
                if (!mcpMode)
                {
                    splash = CreateSplash(launcher);
                    splash.Show();
                    splash.Refresh();
                }
                if (!IsCacheValid(cacheDir, key))
                    EnsureCache(cacheDir, key, splash);
                CleanupOldCaches(cacheRoot, key);

                string child = Path.Combine(cacheDir, "DataPilot.exe");
                Environment.SetEnvironmentVariable("DATAPILOT_APP_BASE_DIR", originalDir);
                Environment.SetEnvironmentVariable("DATAPILOT_LAUNCHER_PATH", launcher);

                if (mcpMode || legacyGui)
                {
                    if (splash != null && !splash.IsDisposed)
                    {
                        splash.Close();
                        splash.Dispose();
                        splash = null;
                    }
                    return RunChild(child, args, originalDir, mcpMode);
                }
                return RunNativeGui(child, launcher, originalDir, cacheRoot, cacheDir, splash);
            }
            finally
            {
                if (splash != null && !splash.IsDisposed)
                {
                    splash.Close();
                    splash.Dispose();
                }
                ReleaseGuiInstance();
            }
        }
        catch (Exception ex)
        {
            string message = "DataPilot 缓存启动失败：" + ex.Message;
            if (mcpMode)
            {
                WriteStderr(message);
                return 2;
            }
            MessageBox.Show(message, "DataPilot", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 2;
        }
    }

    private static int RunChild(string child, string[] args, string originalDir, bool mcpMode)
    {
        if (!mcpMode)
        {
            ProcessStartInfo startInfo = new ProcessStartInfo();
            startInfo.FileName = child;
            startInfo.Arguments = BuildArguments(args);
            startInfo.WorkingDirectory = originalDir;
            startInfo.UseShellExecute = false;
            startInfo.CreateNoWindow = true;
            using (Process process = Process.Start(startInfo))
            {
                if (process == null)
                    throw new InvalidOperationException("无法启动缓存中的 DataPilot.exe");
                process.WaitForExit();
                return process.ExitCode;
            }
        }

        StringBuilder commandLine = new StringBuilder();
        commandLine.Append(QuoteArgument(child));
        if (args.Length > 0)
        {
            commandLine.Append(' ');
            commandLine.Append(BuildArguments(args));
        }

        STARTUPINFO startupInfo = new STARTUPINFO();
        startupInfo.cb = (uint)Marshal.SizeOf(typeof(STARTUPINFO));
        startupInfo.dwFlags = STARTF_USESTDHANDLES;
        startupInfo.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        startupInfo.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
        startupInfo.hStdError = GetStdHandle(STD_ERROR_HANDLE);
        MakeHandleInheritable(startupInfo.hStdInput);
        MakeHandleInheritable(startupInfo.hStdOutput);
        MakeHandleInheritable(startupInfo.hStdError);

        PROCESS_INFORMATION processInfo;
        if (!CreateProcessW(null, commandLine, IntPtr.Zero, IntPtr.Zero, true, 0, IntPtr.Zero,
            originalDir, ref startupInfo, out processInfo))
        {
            throw new InvalidOperationException("无法启动缓存中的 DataPilot.exe，Win32 错误 " + Marshal.GetLastWin32Error());
        }

        try
        {
            WaitForSingleObject(processInfo.hProcess, INFINITE);
            uint exitCode;
            if (!GetExitCodeProcess(processInfo.hProcess, out exitCode))
                throw new InvalidOperationException("无法读取 DataPilot 退出码，Win32 错误 " + Marshal.GetLastWin32Error());
            return unchecked((int)exitCode);
        }
        finally
        {
            CloseHandle(processInfo.hThread);
            CloseHandle(processInfo.hProcess);
        }
    }

    private static int RunNativeGui(string child, string launcher, string originalDir,
        string cacheRoot, string cacheDir, Form splash)
    {
        string nativeDir = EnsureNativeRuntime(cacheDir);
        SetDllDirectory(nativeDir);

        ProcessStartInfo startInfo = new ProcessStartInfo();
        startInfo.FileName = child;
        startInfo.Arguments = "--webui-service";
        startInfo.WorkingDirectory = originalDir;
        startInfo.UseShellExecute = false;
        startInfo.CreateNoWindow = true;
        startInfo.RedirectStandardOutput = true;
        startInfo.RedirectStandardError = true;
        startInfo.EnvironmentVariables["DATAPILOT_APP_BASE_DIR"] = originalDir;
        startInfo.EnvironmentVariables["DATAPILOT_LAUNCHER_PATH"] = launcher;
        startInfo.EnvironmentVariables["DATAPILOT_NATIVE"] = "1";

        using (Process process = Process.Start(startInfo))
        {
            if (process == null)
                throw new InvalidOperationException("无法启动 DataPilot 本地服务");
            StringBuilder stderr = new StringBuilder();
            object stderrLock = new object();
            process.ErrorDataReceived += (sender, args) =>
            {
                if (args.Data != null)
                {
                    lock (stderrLock)
                        stderr.AppendLine(args.Data);
                }
            };
            process.BeginErrorReadLine();
            try
            {
                Task<Tuple<int, string>> readyTask = Task.Run(() => ReadReady(process, stderr, stderrLock));
                if (splash != null && !splash.IsDisposed)
                {
                    splash.Close();
                    splash.Dispose();
                }

                string hostPath = Path.Combine(nativeDir, "NativeWebViewHost.dll");
                Assembly host = Assembly.LoadFrom(hostPath);
                Type hostType = host.GetType("NativeWebViewHost", true);
                var method = hostType.GetMethod("Run", BindingFlags.Public | BindingFlags.Static);
                if (method == null)
                    throw new InvalidOperationException("原生 WebView2 宿主缺少 Run 方法");
                string userDataFolder = Path.Combine(cacheRoot, "WebView2");
                Directory.CreateDirectory(userDataFolder);
                object result = method.Invoke(null, new object[]
                {
                    readyTask,
                    launcher,
                    userDataFolder,
                    GuiWindowTitle
                });
                return result == null ? 0 : Convert.ToInt32(result);
            }
            finally
            {
                KillProcessTree(process);
            }
        }
    }

    private static Tuple<int, string> ReadReady(Process process, StringBuilder stderr, object stderrLock)
    {
        DateTime deadline = DateTime.UtcNow.AddSeconds(180);
        while (DateTime.UtcNow < deadline)
        {
            int remaining = Math.Max(1, (int)(deadline - DateTime.UtcNow).TotalMilliseconds);
            Task<string> readTask = process.StandardOutput.ReadLineAsync();
            if (!readTask.Wait(remaining))
                throw new TimeoutException("等待 DataPilot 本地服务就绪超时");
            string line = readTask.Result;
            if (line == null)
            {
                string details;
                lock (stderrLock)
                    details = stderr.ToString();
                throw new InvalidOperationException("DataPilot 本地服务在就绪前退出" + (string.IsNullOrEmpty(details) ? "" : "：" + details));
            }
            Match portMatch = Regex.Match(line, "\"port\"\\s*:\\s*(\\d+)");
            Match tokenMatch = Regex.Match(line, "\"token\"\\s*:\\s*\"([^\"]+)\"");
            if (portMatch.Success && tokenMatch.Success)
                return Tuple.Create(int.Parse(portMatch.Groups[1].Value), tokenMatch.Groups[1].Value);
        }
        throw new TimeoutException("等待 DataPilot 本地服务就绪超时");
    }

    private static string EnsureNativeRuntime(string cacheDir)
    {
        string nativeDir = Path.Combine(cacheDir, "_native");
        Directory.CreateDirectory(nativeDir);
        ExtractResourceToFile(NativeHostResource, Path.Combine(nativeDir, "NativeWebViewHost.dll"));
        ExtractResourceToFile(WebView2CoreResource, Path.Combine(nativeDir, "Microsoft.Web.WebView2.Core.dll"));
        ExtractResourceToFile(WebView2WinFormsResource, Path.Combine(nativeDir, "Microsoft.Web.WebView2.WinForms.dll"));
        ExtractResourceToFile(WebView2LoaderResource, Path.Combine(nativeDir, "WebView2Loader.dll"));
        return nativeDir;
    }

    private static void ExtractResourceToFile(string resourceName, string destination)
    {
        if (File.Exists(destination))
            return;
        using (Stream input = OpenResource(resourceName))
        using (FileStream output = File.Create(destination))
            input.CopyTo(output);
    }

    private static bool ClaimGuiInstance()
    {
        for (int attempt = 0; attempt < 50; attempt++)
        {
            IntPtr handle = CreateMutexW(IntPtr.Zero, false, GuiMutexName);
            if (handle == IntPtr.Zero)
                throw new InvalidOperationException("无法创建 DataPilot 单实例互斥量");
            if (Marshal.GetLastWin32Error() == ERROR_ALREADY_EXISTS)
            {
                CloseHandle(handle);
                if (!HandleExistingInstance())
                    return false;
                Thread.Sleep(100);
                continue;
            }
            _guiMutexHandle = handle;
            return true;
        }
        RestoreExistingGuiWindow();
        return false;
    }

    private static bool HandleExistingInstance()
    {
        IntPtr hwnd = FindGuiWindow();
        if (hwnd == IntPtr.Zero)
        {
            RestoreExistingGuiWindow();
            return false;
        }
        string selfPath = Assembly.GetExecutingAssembly().Location;
        string existingPath = GetWindowProcessPath(hwnd);
        bool sameExe = string.Equals(existingPath, selfPath, StringComparison.OrdinalIgnoreCase);
        if (sameExe)
        {
            RestoreExistingGuiWindow();
            return false;
        }
        int answer = MessageBoxW(
            IntPtr.Zero,
            "检测到另一个版本的 DataPilot 正在运行：\r\n" + (existingPath ?? "(未知路径)")
                + "\r\n\r\n是否关闭它并启动新版本？",
            "DataPilot",
            MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2);
        if (answer != IDYES)
        {
            RestoreExistingGuiWindow();
            return false;
        }
        StopExistingInstance(hwnd);
        return true;
    }

    private static string GetWindowProcessPath(IntPtr hwnd)
    {
        try
        {
            uint pid;
            GetWindowThreadProcessId(hwnd, out pid);
            if (pid == 0)
                return null;
            IntPtr process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid);
            if (process == IntPtr.Zero)
                return null;
            try
            {
                StringBuilder buffer = new StringBuilder(1024);
                int size = buffer.Capacity;
                if (QueryFullProcessImageNameW(process, 0, buffer, ref size))
                    return buffer.ToString();
                return null;
            }
            finally
            {
                CloseHandle(process);
            }
        }
        catch
        {
            return null;
        }
    }

    private static void StopExistingInstance(IntPtr hwnd)
    {
        uint pid;
        GetWindowThreadProcessId(hwnd, out pid);
        PostMessage(hwnd, WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
        for (int i = 0; i < 50; i++)
        {
            if (!IsWindow(hwnd))
                break;
            Thread.Sleep(100);
        }
        if (pid != 0 && IsWindow(hwnd))
        {
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = "taskkill.exe",
                    Arguments = "/F /T /PID " + pid,
                    UseShellExecute = false,
                    CreateNoWindow = true
                }).WaitForExit(5000);
            }
            catch
            {
            }
        }
    }

    private static void ReleaseGuiInstance()
    {
        if (_guiMutexHandle != IntPtr.Zero)
        {
            CloseHandle(_guiMutexHandle);
            _guiMutexHandle = IntPtr.Zero;
        }
    }

    private static void RestoreExistingGuiWindow()
    {
        for (int attempt = 0; attempt < 100; attempt++)
        {
            IntPtr hwnd = FindGuiWindow();
            if (hwnd != IntPtr.Zero)
            {
                ShowWindow(hwnd, IsIconic(hwnd) ? SW_RESTORE : SW_SHOW);
                SetForegroundWindow(hwnd);
                return;
            }
            Thread.Sleep(100);
        }
        MessageBox.Show(
            "DataPilot 正在启动中，请稍候片刻再试。",
            "DataPilot",
            MessageBoxButtons.OK,
            MessageBoxIcon.Information);
    }

    private static IntPtr FindGuiWindow()
    {
        IntPtr found = IntPtr.Zero;
        EnumWindows((hwnd, lparam) =>
        {
            int length = GetWindowTextLengthW(hwnd);
            if (length <= 0)
                return true;
            StringBuilder buffer = new StringBuilder(length + 1);
            GetWindowTextW(hwnd, buffer, buffer.Capacity);
            if (buffer.ToString().StartsWith(GuiWindowTitle, StringComparison.Ordinal))
            {
                found = hwnd;
                return false;
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }

    private static void KillProcessTree(Process process)
    {
        try
        {
            if (!process.HasExited)
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = "taskkill.exe",
                    Arguments = "/F /T /PID " + process.Id,
                    UseShellExecute = false,
                    CreateNoWindow = true
                }).WaitForExit(5000);
            }
        }
        catch
        {
            try
            {
                if (!process.HasExited)
                    process.Kill();
            }
            catch
            {
            }
        }
    }

    private static void MakeHandleInheritable(IntPtr handle)
    {
        if (handle == IntPtr.Zero || handle == new IntPtr(-1))
            throw new InvalidOperationException("MCP 标准句柄不可用");
        if (!SetHandleInformation(handle, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT))
            throw new InvalidOperationException("无法继承 MCP 标准句柄，Win32 错误 " + Marshal.GetLastWin32Error());
    }

    private static string GetCacheRoot()
    {
        string configured = Environment.GetEnvironmentVariable("DATAPILOT_CACHE_DIR");
        if (!string.IsNullOrWhiteSpace(configured))
            return Path.GetFullPath(configured);

        string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        if (string.IsNullOrWhiteSpace(localAppData))
            localAppData = Path.GetTempPath();
        return Path.Combine(localAppData, "DataPilot", "cache");
    }

    private static bool IsCacheValid(string cacheDir, string key)
    {
        string exe = Path.Combine(cacheDir, "DataPilot.exe");
        string marker = Path.Combine(cacheDir, ".complete");
        return File.Exists(exe) && File.Exists(marker) && File.ReadAllText(marker).Trim() == key;
    }

    private static void EnsureCache(string cacheDir, string key, Form splash)
    {
        string cacheRoot = Path.GetDirectoryName(cacheDir);
        Directory.CreateDirectory(cacheRoot);
        string mutexName = "Local\\DataPilotCache-" + key;
        using (Mutex mutex = new Mutex(false, mutexName))
        {
            bool locked = false;
            try
            {
                try
                {
                    locked = mutex.WaitOne(TimeSpan.FromMinutes(10));
                }
                catch (AbandonedMutexException)
                {
                    locked = true;
                }
                if (!locked)
                    throw new TimeoutException("等待 DataPilot 缓存解压超时");

                if (IsCacheValid(cacheDir, key))
                    return;

                string tempDir = Path.Combine(cacheRoot, ".tmp-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(tempDir);
                try
                {
                    using (Stream payload = OpenResource(PayloadResource))
                    using (ZipArchive archive = new ZipArchive(payload, ZipArchiveMode.Read))
                    {
                        int count = 0;
                        foreach (ZipArchiveEntry entry in archive.Entries)
                        {
                            ExtractEntry(entry, tempDir);
                            count++;
                            if (splash != null && count % 100 == 0)
                            {
                                SetSplashText(splash, "正在准备 DataPilot 运行环境… " + count);
                                Application.DoEvents();
                            }
                        }
                    }
                    File.WriteAllText(Path.Combine(tempDir, ".complete"), key, new UTF8Encoding(false));

                    if (Directory.Exists(cacheDir))
                    {
                        string invalidDir = Path.Combine(cacheRoot, ".invalid-" + Guid.NewGuid().ToString("N"));
                        Directory.Move(cacheDir, invalidDir);
                        TryDeleteTree(invalidDir);
                    }
                    Directory.Move(tempDir, cacheDir);
                }
                catch
                {
                    TryDeleteTree(tempDir);
                    throw;
                }
            }
            finally
            {
                if (locked)
                    mutex.ReleaseMutex();
            }
        }
    }

    private static void CleanupOldCaches(string cacheRoot, string currentKey)
    {
        try
        {
            if (!Directory.Exists(cacheRoot))
                return;
            foreach (string dir in Directory.GetDirectories(cacheRoot))
            {
                string name = Path.GetFileName(dir);
                bool isKey = name.Length == 64 && IsLowerHex(name);
                bool isStale = name.StartsWith(".tmp-", StringComparison.Ordinal)
                    || name.StartsWith(".invalid-", StringComparison.Ordinal)
                    || name.StartsWith(".garbage-", StringComparison.Ordinal);
                if ((!isKey && !isStale) || name == currentKey)
                    continue;
                try
                {
                    // 先改名再删：目录内有文件被占用时 Move 会失败，据此跳过正在使用的版本。
                    string garbage = Path.Combine(cacheRoot, ".garbage-" + Guid.NewGuid().ToString("N"));
                    Directory.Move(dir, garbage);
                    TryDeleteTree(garbage);
                }
                catch
                {
                }
            }
        }
        catch
        {
        }
    }

    private static bool IsLowerHex(string text)
    {
        foreach (char c in text)
        {
            bool hex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
            if (!hex)
                return false;
        }
        return true;
    }

    private static void ExtractEntry(ZipArchiveEntry entry, string destinationRoot)
    {
        string relative = entry.FullName.Replace('/', Path.DirectorySeparatorChar).Replace('\\', Path.DirectorySeparatorChar);
        if (Path.IsPathRooted(relative))
            throw new InvalidDataException("缓存包包含非法路径：" + entry.FullName);

        string[] parts = relative.Split(Path.DirectorySeparatorChar);
        foreach (string part in parts)
        {
            if (part == ".." || part.IndexOf(':') >= 0)
                throw new InvalidDataException("缓存包包含非法路径：" + entry.FullName);
        }

        string destination = Path.GetFullPath(Path.Combine(destinationRoot, relative));
        string rootWithSeparator = destinationRoot.TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        if (!destination.StartsWith(rootWithSeparator, StringComparison.OrdinalIgnoreCase) && destination != destinationRoot)
            throw new InvalidDataException("缓存包路径越界：" + entry.FullName);

        if (string.IsNullOrEmpty(entry.Name))
        {
            Directory.CreateDirectory(destination);
            return;
        }

        string parent = Path.GetDirectoryName(destination);
        if (!string.IsNullOrEmpty(parent))
            Directory.CreateDirectory(parent);
        using (Stream input = entry.Open())
        using (FileStream output = File.Create(destination))
        {
            input.CopyTo(output);
        }
    }

    private static Form CreateSplash(string launcher)
    {
        Form form = new Form();
        form.Text = "DataPilot";
        form.Size = new Size(380, 96);
        form.StartPosition = FormStartPosition.CenterScreen;
        form.FormBorderStyle = FormBorderStyle.FixedDialog;
        form.ControlBox = false;
        form.MaximizeBox = false;
        form.MinimizeBox = false;
        form.TopMost = true;
        try
        {
            form.Icon = Icon.ExtractAssociatedIcon(launcher);
        }
        catch
        {
        }
        Label label = new Label();
        label.Dock = DockStyle.Fill;
        label.TextAlign = ContentAlignment.MiddleCenter;
        label.Text = "正在准备 DataPilot 运行环境…";
        form.Controls.Add(label);
        return form;
    }

    private static void SetSplashText(Form form, string text)
    {
        if (form.Controls.Count > 0)
            form.Controls[0].Text = text;
        form.Refresh();
    }

    private static string BuildArguments(string[] args)
    {
        StringBuilder result = new StringBuilder();
        foreach (string arg in args)
        {
            if (result.Length > 0)
                result.Append(' ');
            result.Append(QuoteArgument(arg));
        }
        return result.ToString();
    }

    private static string QuoteArgument(string arg)
    {
        StringBuilder result = new StringBuilder();
        result.Append('"');
        int backslashes = 0;
        foreach (char c in arg)
        {
            if (c == '\\')
            {
                backslashes++;
                continue;
            }
            if (c == '"')
            {
                result.Append('\\', backslashes * 2 + 1);
                result.Append('"');
                backslashes = 0;
                continue;
            }
            result.Append('\\', backslashes);
            result.Append(c);
            backslashes = 0;
        }
        result.Append('\\', backslashes * 2);
        result.Append('"');
        return result.ToString();
    }

    private static string ReadResource(string name)
    {
        using (Stream stream = OpenResource(name))
        using (StreamReader reader = new StreamReader(stream, Encoding.UTF8, true))
            return reader.ReadToEnd();
    }

    private static Stream OpenResource(string name)
    {
        Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
        if (stream == null)
            throw new InvalidOperationException("缓存启动器缺少内嵌资源：" + name);
        return stream;
    }

    private static void ValidateKey(string key)
    {
        if (key.Length != 64)
            throw new InvalidOperationException("缓存密钥格式无效");
        foreach (char c in key)
        {
            if (!Uri.IsHexDigit(c))
                throw new InvalidOperationException("缓存密钥格式无效");
        }
    }

    private static void TryDeleteTree(string path)
    {
        try
        {
            if (Directory.Exists(path))
                Directory.Delete(path, true);
        }
        catch
        {
        }
    }

    private const int STD_INPUT_HANDLE = -10;
    private const int STD_OUTPUT_HANDLE = -11;
    private const int STD_ERROR_HANDLE = -12;
    private const uint STARTF_USESTDHANDLES = 0x00000100;
    private const uint HANDLE_FLAG_INHERIT = 0x00000001;
    private const uint INFINITE = 0xFFFFFFFF;
    private const int ERROR_ALREADY_EXISTS = 183;
    private const int SW_SHOW = 5;
    private const int SW_RESTORE = 9;
    private const int MB_YESNO = 0x00000004;
    private const int MB_ICONQUESTION = 0x00000020;
    private const int MB_DEFBUTTON2 = 0x00000100;
    private const int IDYES = 6;
    private const int WM_CLOSE = 0x0010;
    private const uint PROCESS_QUERY_LIMITED_INFORMATION = 0x1000;

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct STARTUPINFO
    {
        public uint cb;
        public string lpReserved;
        public string lpDesktop;
        public string lpTitle;
        public uint dwX;
        public uint dwY;
        public uint dwXSize;
        public uint dwYSize;
        public uint dwXCountChars;
        public uint dwYCountChars;
        public uint dwFillAttribute;
        public uint dwFlags;
        public ushort wShowWindow;
        public ushort cbReserved2;
        public IntPtr lpReserved2;
        public IntPtr hStdInput;
        public IntPtr hStdOutput;
        public IntPtr hStdError;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct PROCESS_INFORMATION
    {
        public IntPtr hProcess;
        public IntPtr hThread;
        public uint dwProcessId;
        public uint dwThreadId;
    }

    private static void WriteStderr(string message)
    {
        IntPtr handle = GetStdHandle(STD_ERROR_HANDLE);
        if (handle == IntPtr.Zero || handle == new IntPtr(-1))
            return;
        byte[] bytes = new UTF8Encoding(false).GetBytes(message + Environment.NewLine);
        uint written;
        WriteFile(handle, bytes, (uint)bytes.Length, out written, IntPtr.Zero);
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CreateProcessW(
        string lpApplicationName,
        StringBuilder lpCommandLine,
        IntPtr lpProcessAttributes,
        IntPtr lpThreadAttributes,
        [MarshalAs(UnmanagedType.Bool)] bool bInheritHandles,
        uint dwCreationFlags,
        IntPtr lpEnvironment,
        string lpCurrentDirectory,
        ref STARTUPINFO lpStartupInfo,
        out PROCESS_INFORMATION lpProcessInformation);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetHandleInformation(IntPtr hObject, uint dwMask, uint dwFlags);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint WaitForSingleObject(IntPtr hHandle, uint dwMilliseconds);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetExitCodeProcess(IntPtr hProcess, out uint lpExitCode);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CloseHandle(IntPtr hObject);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr GetStdHandle(int nStdHandle);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool WriteFile(IntPtr hFile, byte[] lpBuffer, uint nNumberOfBytesToWrite,
        out uint lpNumberOfBytesWritten, IntPtr lpOverlapped);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateMutexW(IntPtr lpMutexAttributes, [MarshalAs(UnmanagedType.Bool)] bool bInitialOwner,
        string lpName);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetDllDirectory(string lpPathName);

    private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetWindowTextLengthW(IntPtr hWnd);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetWindowTextW(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool IsIconic(IntPtr hWnd);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetForegroundWindow(IntPtr hWnd);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBoxW(IntPtr hWnd, string lpText, string lpCaption, uint uType);

    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool PostMessage(IntPtr hWnd, int Msg, IntPtr wParam, IntPtr lParam);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool IsWindow(IntPtr hWnd);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr OpenProcess(uint dwDesiredAccess, [MarshalAs(UnmanagedType.Bool)] bool bInheritHandle, uint dwProcessId);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool QueryFullProcessImageNameW(IntPtr hProcess, uint dwFlags, StringBuilder lpExeName, ref int lpdwSize);
}
