using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class Native {
    internal delegate bool EnumProc(IntPtr handle, IntPtr parameter);
    [StructLayout(LayoutKind.Sequential)] internal struct Point { internal int X; internal int Y; }
    [StructLayout(LayoutKind.Sequential)] internal struct Rect { internal int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] internal static extern IntPtr FindWindow(string name, string title);
    [DllImport("user32.dll")] internal static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string name, string title);
    [DllImport("user32.dll")] internal static extern bool EnumWindows(EnumProc callback, IntPtr parameter);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] internal static extern int GetClassName(IntPtr handle, StringBuilder value, int capacity);
    [DllImport("user32.dll")] internal static extern bool GetCursorPos(out Point point);
    [DllImport("user32.dll")] internal static extern IntPtr GetParent(IntPtr handle);
    [DllImport("user32.dll", SetLastError=true)] internal static extern IntPtr SetParent(IntPtr child, IntPtr parent);
    [DllImport("user32.dll", SetLastError=true)] internal static extern bool SetWindowPos(IntPtr handle, IntPtr after, int x, int y, int width, int height, uint flags);
    [DllImport("user32.dll")] internal static extern IntPtr SendMessageTimeout(IntPtr handle, uint message, IntPtr wParam, IntPtr lParam, uint flags, uint timeout, out IntPtr result);
    [DllImport("user32.dll")] internal static extern bool ShowWindow(IntPtr handle, int command);
    [DllImport("user32.dll")] internal static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] internal static extern int GetWindowLong(IntPtr handle, int index);
    [DllImport("user32.dll")] internal static extern int SetWindowLong(IntPtr handle, int index, int value);
    [DllImport("user32.dll")] internal static extern bool IsWindow(IntPtr handle);
}

internal sealed class WallpaperForm : Form {
    private readonly JavaScriptSerializer json = new JavaScriptSerializer();
    private readonly WebView2 web = new WebView2();
    private readonly Timer timer = new Timer();
    private readonly NotifyIcon tray = new NotifyIcon();
    private readonly string stateFile;
    private readonly string statusFile;
    private readonly string initialUrl;
    private string currentUrl;
    private string error = "";
    private IntPtr worker = IntPtr.Zero;
    private bool busy;
    private bool ready;
    private bool pageLoaded;
    private bool closing;

    private DateTime lastStateRead = DateTime.MinValue;
    private DateTime lastStatusWrite = DateTime.MinValue;
    private DateTime lastAttachCheck = DateTime.MinValue;
    private Rectangle bounds;
    private int updates;
    private double x;
    private double y;

    internal WallpaperForm(string url, string state) {
        initialUrl = url;
        currentUrl = url;
        stateFile = Path.GetFullPath(state);
        statusFile = stateFile + ".status.json";
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        BackColor = Color.Black;
        bounds = Screen.PrimaryScreen.Bounds;
        Bounds = bounds;
        Text = "景窗交互桌面";
        web.Dock = DockStyle.Fill;
        Controls.Add(web);
        tray.Icon = SystemIcons.Application;
        tray.Text = "景窗 · 交互壁纸";
        ContextMenuStrip menu = new ContextMenuStrip();
        menu.Items.Add("打开景窗", null, delegate { OpenEditor(); });
        menu.Items.Add("退出并还原桌面", null, delegate { Close(); });
        tray.ContextMenuStrip = menu;
        tray.DoubleClick += delegate { OpenEditor(); };
        timer.Interval = 33;
        timer.Tick += OnTick;
        Shown += async delegate { await Initialize(); };
        FormClosed += delegate {
            closing = true;
            timer.Stop();
            tray.Visible = false;
            tray.Dispose();
            web.Dispose();
            WriteStatus(false);
        };
    }

    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams {
        get {
            CreateParams cp = base.CreateParams;
            cp.ExStyle |= 0x08000000 | 0x00000080; // No activation, tool window.
            return cp;
        }
    }

    private void OpenEditor() {
        try { System.Diagnostics.Process.Start(new Uri(currentUrl).GetLeftPart(UriPartial.Authority) + "/"); }
        catch (Exception ex) { error = ex.Message; WriteStatus(true); }
    }

    private IntPtr FindDesktopLayer() {
        IntPtr progman = Native.FindWindow("Progman", null);
        if (progman == IntPtr.Zero) throw new InvalidOperationException("Windows Explorer 桌面不可用。");
        IntPtr ignored;
        Native.SendMessageTimeout(progman, 0x052C, IntPtr.Zero, IntPtr.Zero, 2, 1500, out ignored);
        IntPtr layer = IntPtr.Zero;
        Native.EnumWindows(delegate(IntPtr top, IntPtr parameter) {
            IntPtr icons = Native.FindWindowEx(top, IntPtr.Zero, "SHELLDLL_DefView", null);
            if (icons != IntPtr.Zero) {
                IntPtr next = Native.FindWindowEx(IntPtr.Zero, top, "WorkerW", null);
                if (next != IntPtr.Zero) layer = next;
            }
            return true;
        }, IntPtr.Zero);
        // New Windows 11 builds place the backing WorkerW inside Progman.
        if (layer == IntPtr.Zero) layer = Native.FindWindowEx(progman, IntPtr.Zero, "WorkerW", null);
        if (layer == IntPtr.Zero) throw new InvalidOperationException("找不到桌面壁纸图层，请重启资源管理器后重试。");
        return layer;
    }

    private void Attach() {
        worker = FindDesktopLayer();
        Native.ShowWindow(worker, 5);
        TopLevel = false;
        Native.SetParent(Handle, worker);
        if (Native.GetParent(Handle) != worker) throw new InvalidOperationException("Windows 拒绝连接壁纸图层，错误码 " + Marshal.GetLastWin32Error());
        int style = Native.GetWindowLong(Handle, -16);
        style = (style & ~unchecked((int)0x80000000)) | 0x40000000;
        Native.SetWindowLong(Handle, -16, style);
        bounds = Screen.PrimaryScreen.Bounds;
        Native.SetWindowPos(Handle, IntPtr.Zero, 0, 0, bounds.Width, bounds.Height, 0x0010 | 0x0040 | 0x0020);
        web.Size = new Size(bounds.Width, bounds.Height);
        Show();
        tray.Visible = true;
    }

    private async Task Initialize() {
        try {
            Attach();
            string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SceneWindow", "WebView2");
            CoreWebView2Environment environment = await CoreWebView2Environment.CreateAsync(null, profile);
            await web.EnsureCoreWebView2Async(environment);
            web.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
            web.CoreWebView2.Settings.AreDevToolsEnabled = false;
            web.CoreWebView2.Settings.IsStatusBarEnabled = false;
            web.CoreWebView2.Settings.IsZoomControlEnabled = false;
            web.CoreWebView2.PermissionRequested += delegate(object sender, CoreWebView2PermissionRequestedEventArgs args) {
                args.State = CoreWebView2PermissionState.Deny;
            };
            web.CoreWebView2.NewWindowRequested += delegate(object sender, CoreWebView2NewWindowRequestedEventArgs args) {
                args.Handled = true;
            };
            web.NavigationStarting += delegate(object sender, CoreWebView2NavigationStartingEventArgs args) {
                if (!ValidUrl(args.Uri)) args.Cancel = true;
                ready = false;
                pageLoaded = false;
            };
            web.NavigationCompleted += delegate(object sender, CoreWebView2NavigationCompletedEventArgs args) {
                pageLoaded = args.IsSuccess;
                if (!args.IsSuccess) error = "壁纸页面加载失败：" + args.WebErrorStatus;
                else error = "";
                WriteStatus(true);
            };
            web.Source = new Uri(initialUrl);
            timer.Start();
            WriteStatus(true);
        } catch (Exception ex) {
            error = ex.Message;
            WriteStatus(false);

            Close();
        }
    }

    internal static bool ValidUrl(string value) {
        Uri uri;
        return Uri.TryCreate(value, UriKind.Absolute, out uri) &&
            uri.Scheme == "http" && (uri.Host == "127.0.0.1" || uri.Host == "localhost") &&
            uri.AbsolutePath.StartsWith("/wallpaper/", StringComparison.Ordinal);
    }

    private void ReadState() {
        if (!File.Exists(stateFile)) return;
        try {
            Dictionary<string, object> value = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(stateFile, Encoding.UTF8));
            object item;
            if (value.TryGetValue("stop", out item) && Convert.ToBoolean(item)) { Close(); return; }
            if (value.TryGetValue("owner_pid", out item)) {
                try {
                    using (var owner = System.Diagnostics.Process.GetProcessById(Convert.ToInt32(item))) {
                        if (owner.HasExited) { Close(); return; }
                    }
                } catch (ArgumentException) { Close(); return; }
            }
            if (value.TryGetValue("url", out item)) {
                string next = Convert.ToString(item);
                if (next != currentUrl && ValidUrl(next)) {
                    currentUrl = next;
                    error = "";
                    ready = false;
                    web.Source = new Uri(next);
                    WriteStatus(true);
                }
            }
        } catch (IOException) {
            // An atomic state replacement may race one timer tick.
        } catch (Exception ex) {
            error = "桌面控制文件无效：" + ex.Message;
        }
    }

    private async void OnTick(object sender, EventArgs args) {
        if (closing || busy) return;
        DateTime now = DateTime.UtcNow;
        if ((now - lastStateRead).TotalMilliseconds > 400) {
            lastStateRead = now;
            ReadState();
        }
        if (closing) return;
        if ((now - lastAttachCheck).TotalSeconds > 3) {
            lastAttachCheck = now;
            if (!Native.IsWindow(worker) || Native.GetParent(Handle) != worker) {
                try { Attach(); }
                catch (Exception ex) { error = ex.Message; Close(); return; }
            }
        }
        Native.Point point;
        if (Native.GetCursorPos(out point)) {
            x = Math.Max(-1, Math.Min(1, (point.X - bounds.Left) * 2.0 / bounds.Width - 1));
            y = Math.Max(-1, Math.Min(1, (point.Y - bounds.Top) * 2.0 / bounds.Height - 1));
        }
        if (pageLoaded && web.CoreWebView2 != null) {
            busy = true;
            try {
                string script = "(()=>{if(typeof window.wallpaperPointer==='function'){window.wallpaperPointer(" +
                    x.ToString("R", System.Globalization.CultureInfo.InvariantCulture) + "," +
                    y.ToString("R", System.Globalization.CultureInfo.InvariantCulture) + ");return true;}return false;})()";
                string result = await web.CoreWebView2.ExecuteScriptAsync(script);
                ready = result == "true";
                if (ready) updates++;
            } catch (Exception ex) { error = ex.Message; }
            finally { busy = false; }
        }
        if ((now - lastStatusWrite).TotalSeconds > 1) WriteStatus(true);
    }

    private void WriteStatus(bool running) {
        try {
            lastStatusWrite = DateTime.UtcNow;
            var status = new Dictionary<string, object> {
                { "running", running }, { "ready", ready && running }, { "url", currentUrl },
                { "error", error }, { "process_id", System.Diagnostics.Process.GetCurrentProcess().Id },
                { "hwnd", Handle.ToInt64() }, { "parent", worker.ToInt64() },
                { "pointer_x", x }, { "pointer_y", y }, { "updates", updates },
                { "screen_width", bounds.Width }, { "screen_height", bounds.Height },
                { "timestamp", lastStatusWrite.ToString("o") }
            };
            string folder = Path.GetDirectoryName(statusFile);
            Directory.CreateDirectory(folder);
            string temporary = statusFile + ".tmp";
            File.WriteAllText(temporary, json.Serialize(status), new UTF8Encoding(false));
            if (File.Exists(statusFile)) File.Replace(temporary, statusFile, null);
            else File.Move(temporary, statusFile);
        } catch { }
    }
}

internal static class Program {
    [STAThread]
    private static void Main(string[] args) {
        string url = null, state = null;
        for (int i=0; i<args.Length-1; i++) {
            if (args[i] == "--url") url = args[++i];
            else if (args[i] == "--state") state = args[++i];
        }
        if (!WallpaperForm.ValidUrl(url) || String.IsNullOrEmpty(state)) {
            MessageBox.Show("请通过景窗网页中的「设为桌面」启动。", "景窗");
            return;
        }
        string key;
        using (SHA256 hash = SHA256.Create()) {
            byte[] bytes = hash.ComputeHash(Encoding.UTF8.GetBytes(Path.GetFullPath(state).ToUpperInvariant()));
            key = BitConverter.ToString(bytes).Replace("-", "");
        }
        bool owns;
        using (var instance = new System.Threading.Mutex(true, "Local\\SceneWindow-" + key, out owns)) {
            if (!owns) return;
            Native.SetProcessDPIAware();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new WallpaperForm(url, state));
        }
    }
}
