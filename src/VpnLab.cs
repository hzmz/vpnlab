using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace VpnLab
{
    // ═════════════ 配色 ═════════════
    static class C
    {
        public static readonly Color Bg      = Color.FromArgb(32, 34, 42);    // 窗口底 —— 提亮
        public static readonly Color Card    = Color.FromArgb(44, 47, 58);    // 卡片
        public static readonly Color Inset   = Color.FromArgb(38, 41, 51);    // 日志底
        public static readonly Color Line    = Color.FromArgb(66, 70, 84);    // 描边
        public static readonly Color Text    = Color.FromArgb(242, 244, 248); // 主文字 —— 提亮
        public static readonly Color Dim     = Color.FromArgb(186, 191, 204); // 次要文字 —— 大幅提亮
        public static readonly Color Faint   = Color.FromArgb(150, 156, 170); // 弱化文字 —— 大幅提亮
        public static readonly Color Green   = Color.FromArgb(74, 222, 148);
        public static readonly Color Red     = Color.FromArgb(255, 118, 118);
        public static readonly Color Blue    = Color.FromArgb(122, 174, 255);
        public static readonly Color Amber   = Color.FromArgb(255, 197, 88);
        public static readonly Color Purple  = Color.FromArgb(196, 164, 255);
        public static readonly Color Cyan    = Color.FromArgb(96, 220, 232);
        public static readonly Color LogText = Color.FromArgb(214, 220, 232); // 日志正文
    }

    static class Program
    {
        [DllImport("user32.dll")]
        static extern bool SetProcessDPIAware();

        [DllImport("shcore.dll")]
        static extern int SetProcessDpiAwareness(int value);

        [DllImport("user32.dll")]
        static extern IntPtr GetDC(IntPtr h);

        [DllImport("gdi32.dll")]
        static extern int GetDeviceCaps(IntPtr h, int idx);

        [DllImport("user32.dll")]
        static extern int ReleaseDC(IntPtr h, IntPtr dc);

        [STAThread]
        static void Main()
        {
            string dbg = System.IO.Path.Combine(
                AppDomain.CurrentDomain.BaseDirectory, "dpi-debug.txt");
            try
            {
                IntPtr dc0 = GetDC(IntPtr.Zero);
                int before = GetDeviceCaps(dc0, 88);
                ReleaseDC(IntPtr.Zero, dc0);

                int hr1 = -1, hr2 = -1;
                try { hr1 = SetProcessDpiAwareness(2); } catch (Exception ex) { hr1 = ex.HResult; }
                try { hr2 = SetProcessDPIAware() ? 1 : 0; } catch (Exception ex) { hr2 = ex.HResult; }

                IntPtr dc1 = GetDC(IntPtr.Zero);
                int after = GetDeviceCaps(dc1, 88);
                ReleaseDC(IntPtr.Zero, dc1);

                System.IO.File.WriteAllText(dbg, string.Format(
                    "before={0}  after={1}\r\nSetProcessDpiAwareness(2) hr={2}\r\nSetProcessDPIAware()={3}\r\n",
                    before, after, hr1, hr2));
            }
            catch (Exception ex)
            {
                try { System.IO.File.WriteAllText(dbg, "ERR " + ex); } catch { }
            }

            bool created;
            using (var m = new Mutex(true, "VpnLab_Single_9x2", out created))
            {
                if (!created)
                {
                    MessageBox.Show("VPN-Lab 已在运行中。", "VPN-Lab",
                        MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return;
                }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new MainForm());
            }
        }
    }

    // ═════════════ 工具 ═════════════
    static class Draw
    {
        public static GraphicsPath RoundRect(Rectangle r, int rad)
        {
            var p = new GraphicsPath();
            int d = rad * 2;
            if (d <= 0 || d > r.Width || d > r.Height) { p.AddRectangle(r); return p; }
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        public static void Round(Control c, int rad)
        {
            if (c.Width <= 0 || c.Height <= 0) return;
            using (var p = RoundRect(new Rectangle(0, 0, c.Width, c.Height), rad))
                c.Region = new Region(p);
        }
    }

    // ═════════════ 圆角卡片 ═════════════
    class Card : Panel
    {
        public int Radius = 14;
        public bool ShowBorder = true;

        public Card()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer
                   | ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
            BackColor = C.Card;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            using (var path = Draw.RoundRect(r, Radius))
            {
                using (var b = new SolidBrush(C.Card)) g.FillPath(b, path);
                if (ShowBorder)
                    using (var p = new Pen(C.Line, 1f)) g.DrawPath(p, path);
            }
        }
    }

    // ═════════════ 圆角按钮（自绘，禁用态也清晰可见）═════════════
    class RBtn : Button
    {
        public Color Accent = C.Blue;
        public bool Ghost = false;
        bool hover, down;

        public RBtn()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer
                   | ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
            FlatStyle = FlatStyle.Flat;
            FlatAppearance.BorderSize = 0;
            Font = new Font("Microsoft YaHei UI", 9.5F, FontStyle.Bold);
            ForeColor = Color.White;
            Cursor = Cursors.Hand;
            TabStop = false;
            UseVisualStyleBackColor = false;
            BackColor = Color.Transparent;
        }

        public void Apply()
        {
            Cursor = Enabled ? Cursors.Hand : Cursors.Default;
            Draw.Round(this, 9);
            Invalidate();
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            Draw.Round(this, 9);
        }

        protected override void OnMouseEnter(EventArgs e) { hover = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hover = false; down = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { down = true; Invalidate(); base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { down = false; Invalidate(); base.OnMouseUp(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            // 让父容器背景透出来
            if (Parent != null)
                using (var pb = new SolidBrush(Parent.BackColor))
                    g.FillRectangle(pb, ClientRectangle);

            Color fill, textCol;
            if (!Enabled)
            {
                // 禁用态：明显区别于背景的灰块 + 可读的灰字
                fill = Color.FromArgb(56, 60, 72);
                textCol = Color.FromArgb(140, 146, 160);
            }
            else if (Ghost)
            {
                fill = down ? Color.FromArgb(56, 60, 74)
                     : hover ? Color.FromArgb(64, 68, 84)
                     : Color.FromArgb(50, 53, 65);
                textCol = hover ? C.Text : Color.FromArgb(200, 205, 218);
            }
            else
            {
                fill = down ? ControlPaint.Dark(Accent, 0.18f)
                     : hover ? ControlPaint.Light(Accent, 0.12f)
                     : Accent;
                textCol = Color.White;
            }

            var r = new Rectangle(0, 0, Width - 1, Height - 1);
            using (var path = Draw.RoundRect(r, 9))
            {
                using (var b = new SolidBrush(fill)) g.FillPath(b, path);
                if (Ghost && Enabled)
                    using (var p = new Pen(hover ? C.Line : Color.FromArgb(72, 76, 92), 1f))
                        g.DrawPath(p, path);
            }

            TextRenderer.DrawText(g, Text, Font, new Rectangle(0, 0, Width, Height), textCol,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
        }
    }

    // ═════════════ 暗色菜单渲染 ═════════════
    class DarkMenuRenderer : ToolStripProfessionalRenderer
    {
        public DarkMenuRenderer() : base(new DarkColorTable()) { }
        protected override void OnRenderItemText(ToolStripItemTextRenderEventArgs e)
        {
            e.TextColor = e.Item.Selected ? Color.White : e.Item.ForeColor;
            base.OnRenderItemText(e);
        }
    }

    class DarkColorTable : ProfessionalColorTable
    {
        public override Color MenuItemSelected { get { return Color.FromArgb(70, 74, 90); } }
        public override Color MenuItemBorder { get { return Color.FromArgb(72, 76, 92); } }
        public override Color ToolStripDropDownBackground { get { return Color.FromArgb(50, 53, 65); } }
        public override Color ImageMarginGradientBegin { get { return Color.FromArgb(50, 53, 65); } }
        public override Color ImageMarginGradientMiddle { get { return Color.FromArgb(50, 53, 65); } }
        public override Color ImageMarginGradientEnd { get { return Color.FromArgb(50, 53, 65); } }
    }

    // ═════════════ 主窗体 ═════════════
    public class MainForm : Form
    {
        const string PY = @"C:\Users\admin\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe";
        const string WARPC = @"C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe";
        const int SOCKS = 10808, HTTPP = 10809;
        static readonly string LAB = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');

        Label lblState, lblSub, lblNet;
        Label vNode, vProxy, vGuard, vLatency, vNet, kNode, kProxy, kGuard, kLatency, kNet, kModeKey;
        Label vLoss, kLoss;
        int lossTotal = 0, lossFail = 0;
        Panel dot;
        RBtn btnStart, btnStop, btnTest, btnGuard, btnWarp, btnClear, btnMode;
        RBtn btnEngNodes, btnEngUpdate, btnEngSwitch;
        Panel pnlEngine;
        Label lblEng;
        Label lblMode;
        string curEngine = "xray";
        string curMode = "smart";
        RichTextBox log;
        System.Windows.Forms.Timer ticker, netTick, latTick;
        int latBusy = 0;
        NotifyIcon tray;
        bool busy, guardOn;
        Process guardProc;
        long lastRx, lastTx;

        [DllImport("wininet.dll", SetLastError = true)]
        static extern bool InternetSetOption(IntPtr h, int opt, IntPtr buf, int len);
        [DllImport("dwmapi.dll")]
        static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int val, int size);

        public MainForm()
        {
            Text = "VPN-Lab";

            StartPosition = FormStartPosition.CenterScreen;
            Font = UiFont(9.5F);
            BackColor = C.Bg;
            ForeColor = C.Text;
            DoubleBuffered = true;
            AutoScaleMode = AutoScaleMode.None;   // 完全手动缩放，避免双重缩放
            Icon = MakeIcon();

            BuildUI();
            LoadEngine();
            BuildTray();
            RefreshStatus();

            // 构造时 DPI 已确定，按比例设定窗口尺寸
            float sc = DpiScale;
            ClientSize = new Size((int)(900 * sc), (int)(640 * sc));
            MinimumSize = new Size((int)(790 * sc), (int)(560 * sc));

            ticker = new System.Windows.Forms.Timer { Interval = 2500 };
            ticker.Tick += (s2, e) => RefreshStatus();
            ticker.Start();

            netTick = new System.Windows.Forms.Timer { Interval = 1000 };
            netTick.Tick += (s2, e) => UpdateNet();
            netTick.Start();

            latTick = new System.Windows.Forms.Timer { Interval = 5000 };
            latTick.Tick += (s2, e) => ProbeLatency();
            latTick.Start();
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            try
            {
                int v = 1;
                DwmSetWindowAttribute(Handle, 20, ref v, sizeof(int));
            }
            catch { }
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            WriteLog(string.Format("显示缩放  {0:P0}  ({1} DPI)", DpiScale, (int)(DpiScale * 96)), C.Faint);
        }

        // DPI 缩放系数（96 = 1.0，144 = 1.5）—— 不缓存，每次实时查询
        [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
        [DllImport("gdi32.dll")] static extern int GetDeviceCaps(IntPtr h, int idx);
        [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);

        static int dpiCached = 0;

        public static float DpiScale
        {
            get
            {
                if (dpiCached <= 0)
                {
                    int dpi = 96;
                    try
                    {
                        IntPtr dc = GetDC(IntPtr.Zero);
                        if (dc != IntPtr.Zero)
                        {
                            dpi = GetDeviceCaps(dc, 88);   // LOGPIXELSX
                            ReleaseDC(IntPtr.Zero, dc);
                        }
                    }
                    catch { }
                    if (dpi <= 0) dpi = 96;
                    dpiCached = dpi;
                }
                float s = dpiCached / 96f;
                return s < 1f ? 1f : s;
            }
        }

        public static Font UiFont(float pt, FontStyle st = FontStyle.Regular)
        {
            return new Font("Microsoft YaHei UI", pt, st, GraphicsUnit.Point);
        }

        public static int S(int v) { return (int)(v * DpiScale); }

        static Icon MakeIcon()
        {
            // 客机俯视图标（与 exe 内嵌图标一致）
            var bmp = new Bitmap(32, 32);
            using (var g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.Clear(Color.Transparent);
                using (var b = new SolidBrush(Color.FromArgb(56, 205, 133)))
                    g.FillEllipse(b, 1, 1, 30, 30);

                // 右半边轮廓（机头朝上）
                float[,] half = new float[,] {
                    {16.0f,  2.2f}, {17.4f,  9.5f}, {17.4f, 13.2f},
                    {30.0f, 17.6f}, {30.0f, 20.2f}, {17.4f, 16.6f},
                    {17.4f, 24.0f}, {23.0f, 27.4f}, {23.0f, 29.6f},
                    {16.0f, 28.2f},
                };
                var pts = new System.Collections.Generic.List<PointF>();
                for (int i = 0; i < half.GetLength(0); i++)
                    pts.Add(new PointF(half[i, 0], half[i, 1]));
                for (int i = half.GetLength(0) - 2; i >= 1; i--)
                    pts.Add(new PointF(32f - half[i, 0], half[i, 1]));

                using (var b = new SolidBrush(Color.White))
                    g.FillPolygon(b, pts.ToArray());
                using (var p2 = new Pen(Color.FromArgb(56, 205, 133), 0.8f))
                {
                    p2.StartCap = LineCap.Round; p2.EndCap = LineCap.Round;
                    g.DrawLine(p2, 16f, 4f, 16f, 26f);
                }
            }
            return Icon.FromHandle(bmp.GetHicon());
        }

        // ═════════════ 布局 ═════════════
        void BuildUI()
        {
            var root = new TableLayoutPanel
            {
                Dock = DockStyle.Fill,
                BackColor = C.Bg,
                ColumnCount = 1,
                RowCount = 5,
                Padding = new Padding(S(22), S(8), S(22), S(18))
            };
            root.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            root.RowStyles.Add(new RowStyle(SizeType.Absolute, S(44)));   // 0 标题
            root.RowStyles.Add(new RowStyle(SizeType.Absolute, S(132)));  // 1 状态卡（主视觉）
            root.RowStyles.Add(new RowStyle(SizeType.Absolute, S(64)));   // 2 主操作
            root.RowStyles.Add(new RowStyle(SizeType.Absolute, S(58)));   // 3 引擎+工具
            root.RowStyles.Add(new RowStyle(SizeType.Percent, 100));      // 4 日志
            Controls.Add(root);

            // ═══ 0 标题行 ═══
            var head = new Panel { Dock = DockStyle.Fill, Margin = new Padding(0), BackColor = C.Bg };
            root.Controls.Add(head, 0, 0);

            var title = new Label
            {
                Text = "VPN-LAB",
                Font = new Font("Segoe UI Semibold", 12F, FontStyle.Bold),
                ForeColor = C.Text,
                AutoSize = true,
                Location = new Point(S(2), S(10)),
                BackColor = C.Bg
            };
            head.Controls.Add(title);


            // ═══ 1 状态卡（主视觉，突出当前连接状态）═══
            var statusCard = new Card
            {
                Dock = DockStyle.Fill,
                Margin = new Padding(0, S(2), 0, S(10)),
                Radius = 14
            };
            root.Controls.Add(statusCard, 0, 1);

            dot = new Panel
            {
                Location = new Point(S(26), S(34)),
                Size = new Size(S(18), S(18)),
                BackColor = C.Card
            };
            dot.Paint += DrawDot;
            statusCard.Controls.Add(dot);

            lblState = new Label
            {
                Text = "检测中",
                Font = new Font("Microsoft YaHei UI", 19F, FontStyle.Bold),
                ForeColor = C.Dim,
                AutoSize = true,
                Location = new Point(S(54), S(22)),
                BackColor = C.Card
            };
            statusCard.Controls.Add(lblState);

            lblSub = new Label
            {
                Text = "",
                Font = new Font("Consolas", 8.5F),
                ForeColor = C.Faint,
                AutoSize = true,
                Location = new Point(S(57), S(70)),
                BackColor = C.Card
            };
            statusCard.Controls.Add(lblSub);

            // 右侧统计（竖排更清爽）
            vLatency = StatCompact(statusCard, S(290), "延迟", out kLatency, C.Dim);
            vNet = StatCompact(statusCard, S(378), "网速", out kNet, C.Dim);
            vNode = StatCompact(statusCard, S(568), "节点", out kNode, C.Text);
            vProxy = StatCompact(statusCard, S(640), "系统代理", out kProxy, C.Dim);
            vGuard = StatCompact(statusCard, S(724), "守护", out kGuard, C.Dim);
            lblMode = StatCompact(statusCard, S(800), "模式", out kModeKey, C.Green);


            // 丢包率
            vLoss = StatCompact(statusCard, S(490), "丢包", out kLoss, C.Dim);
            vLoss.Text = "—";
            lblMode.Font = new Font("Microsoft YaHei UI", 11F, FontStyle.Bold);

            // 代理模式（从状态卡移到主操作区）
            btnMode = new RBtn
            {
                Text = "切换模式",
                Accent = C.Blue,
                Ghost = true,
                Size = new Size(S(104), S(42)),
                Font = new Font("Microsoft YaHei UI", 9F, FontStyle.Bold),
                BackColor = C.Card
            };
            btnMode.Click += MODE_Click;
            btnMode.Apply();
            statusCard.Controls.Add(btnMode);

            // ═══ 2 主操作行（视觉权重最高）═══
            var mainBar = new Panel { Dock = DockStyle.Fill, BackColor = C.Bg, Margin = new Padding(0, 0, 0, S(6)) };
            root.Controls.Add(mainBar, 0, 2);

            btnStart = MakeBtn("启动代理", C.Green, 148, false);
            btnStart.Location = new Point(S(0), S(4));
            btnStart.Size = new Size(S(116), S(42));
            mainBar.Controls.Add(btnStart);

            btnStop = MakeBtn("停止", C.Red, 100, false);
            btnStop.Location = new Point(S(124), S(4));
            btnStop.Size = new Size(S(116), S(42));
            mainBar.Controls.Add(btnStop);

            btnTest = MakeBtn("测试连接", C.Blue, 116, true);
            btnTest.Location = new Point(S(248), S(4));
            btnTest.Size = new Size(S(116), S(42));
            mainBar.Controls.Add(btnTest);

            btnWarp = MakeBtn("WARP 兜底", C.Cyan, 116, true);
            btnWarp.Location = new Point(S(372), S(4));
            btnWarp.Size = new Size(S(116), S(42));
            mainBar.Controls.Add(btnWarp);

            // 主操作行右侧放代理模式
            if (btnMode != null)
            {
                mainBar.Controls.Add(btnMode);
                btnMode.Location = new Point(S(496), S(4));
                btnMode.Size = new Size(S(116), S(42));
            }

            // ═══ 3 引擎行（次要操作，明确分区）═══
            var engBar = new Panel { Dock = DockStyle.Fill, BackColor = C.Bg, Margin = new Padding(0, 0, 0, S(6)) };
            root.Controls.Add(engBar, 0, 3);

            // 引擎下拉（自绘）
            pnlEngine = new Panel
            {
                Size = new Size(S(116), S(42)),
                Location = new Point(S(0), S(4)),
                BackColor = C.Bg,
                Cursor = Cursors.Hand
            };
            pnlEngine.Paint += (s2, e2) =>
            {
                var g2 = e2.Graphics;
                g2.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                // 圆角矩形（与按钮统一）
                var rr = new Rectangle(0, 0, pnlEngine.Width - 1, pnlEngine.Height - 1);
                using (var path = Draw.RoundRect(rr, 9))
                {
                    using (var b = new SolidBrush(Color.FromArgb(50, 53, 65)))
                        g2.FillPath(b, path);
                    using (var pen = new Pen(Color.FromArgb(72, 76, 92), 1f))
                        g2.DrawPath(pen, path);
                }
                Color fg = curEngine == "xray" ? C.Green : C.Purple;
                // 右对齐：引擎名靠右，左侧留「引擎」小字
                var capRect = new Rectangle(S(8), 0, S(28), pnlEngine.Height);
                TextRenderer.DrawText(g2, "引擎",
                    new Font("Microsoft YaHei UI", 8F, FontStyle.Regular),
                    capRect, C.Faint,
                    TextFormatFlags.VerticalCenter | TextFormatFlags.Left | TextFormatFlags.NoPadding);
                // 引擎名紧跟在「引擎」后面，左对齐
                var valRect = new Rectangle(S(36), 0, pnlEngine.Width - S(64), pnlEngine.Height);
                TextRenderer.DrawText(g2, curEngine == "xray" ? "Xray" : "SSR",
                    new Font("Microsoft YaHei UI", 9F, FontStyle.Bold),
                    valRect, fg,
                    TextFormatFlags.VerticalCenter | TextFormatFlags.Left | TextFormatFlags.NoPadding);
                using (var pen = new Pen(C.Dim, 1.7f))
                {
                    int cx = pnlEngine.Width - S(16), cy = pnlEngine.Height / 2;
                    g2.DrawLine(pen, cx - 4, cy - 2, cx, cy + 3);
                    g2.DrawLine(pen, cx, cy + 3, cx + 4, cy - 2);
                }
            };
            pnlEngine.Click += (s2, e2) => ShowEngineMenu();
            pnlEngine.Resize += (s2, e2) => Draw.Round(pnlEngine, 9);
            pnlEngine.HandleCreated += (s2, e2) => Draw.Round(pnlEngine, 9);
            engBar.Controls.Add(pnlEngine);

            btnEngNodes = MakeBtn("节点", C.Blue, 72, true);
            btnEngNodes.Location = new Point(S(124), S(4));
            btnEngNodes.Size = new Size(S(116), S(42));
            btnEngNodes.Click += ENG_NODES_Click;
            engBar.Controls.Add(btnEngNodes);

            btnEngUpdate = MakeBtn("更新节点", C.Amber, 116, true);
            btnEngUpdate.Location = new Point(S(248), S(4));
            btnEngUpdate.Size = new Size(S(116), S(42));
            btnEngUpdate.Click += ENG_UPDATE_Click;
            engBar.Controls.Add(btnEngUpdate);

            btnEngSwitch = MakeBtn("换SSR节点", C.Cyan, 116, true);
            btnEngSwitch.Location = new Point(S(372), S(4));
            btnEngSwitch.Size = new Size(S(116), S(42));
            btnEngSwitch.Click += ENG_SWITCH_Click;
            engBar.Controls.Add(btnEngSwitch);

            btnGuard = MakeBtn("守护", C.Purple, 72, true);
            btnGuard.Location = new Point(S(496), S(4));
            btnGuard.Size = new Size(S(116), S(42));
            engBar.Controls.Add(btnGuard);



            // ═══ 4 日志卡 ═══
            var logCard = new Card { Dock = DockStyle.Fill, Margin = new Padding(0), Radius = 12 };
            root.Controls.Add(logCard, 0, 4);

            var logHead = new Panel { Dock = DockStyle.Top, Height = S(32), BackColor = C.Card };
            logCard.Controls.Add(logHead);

            var lt = new Label
            {
                Text = "运行日志",
                Font = new Font("Microsoft YaHei UI", 8.5F, FontStyle.Bold),
                ForeColor = C.Faint,
                AutoSize = true,
                Location = new Point(S(16), S(8)),
                BackColor = C.Card
            };
            logHead.Controls.Add(lt);

            btnClear = MakeBtn("清空", C.Dim, 52, true);
            btnClear.Size = new Size(S(52), S(22));
            btnClear.Font = new Font("Microsoft YaHei UI", 8F);
            btnClear.Anchor = AnchorStyles.Top | AnchorStyles.Right;
            btnClear.Location = new Point(logHead.Width - S(68), S(5));
            btnClear.Apply();
            btnClear.Click += (s, e) => log.Clear();
            logHead.Controls.Add(btnClear);
            logHead.Resize += (s, e) => btnClear.Location = new Point(logHead.Width - S(68), S(5));

            var logPad = new Panel
            {
                Dock = DockStyle.Fill,
                Padding = new Padding(S(14), 0, S(10), S(12)),
                BackColor = C.Card
            };
            logCard.Controls.Add(logPad);
            logPad.BringToFront();

            log = new RichTextBox
            {
                Dock = DockStyle.Fill,
                BorderStyle = BorderStyle.None,
                BackColor = C.Inset,
                ForeColor = Color.FromArgb(150, 200, 150),
                Font = new Font("Consolas", 9F),
                ReadOnly = true,
                WordWrap = false,
                ScrollBars = RichTextBoxScrollBars.Vertical,
                DetectUrls = false
            };
            logPad.Controls.Add(log);

            WriteLog("VPN-Lab 就绪", C.Dim);
            WriteLog("工作目录  " + LAB, C.Faint);
        }

        // 紧凑统计块（标签在上、值在下，间距压缩）
        Label StatCompact(Control host, int x, string key, out Label kl, Color vc)
        {
            kl = new Label
            {
                Text = key,
                Font = new Font("Microsoft YaHei UI", 8F),
                ForeColor = C.Faint,
                AutoSize = true,
                Location = new Point(x, S(26)),
                BackColor = C.Card
            };
            host.Controls.Add(kl);

            var v = new Label
            {
                Text = "—",
                Font = new Font("Consolas", 14F, FontStyle.Bold),
                ForeColor = vc,
                AutoSize = true,
                Location = new Point(x, S(47)),
                BackColor = C.Card
            };
            host.Controls.Add(v);
            return v;
        }


        void DrawDot(object s, PaintEventArgs e)
        {
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            bool up = PortAlive(curEngine == "ssr" ? 1080 : SOCKS);
            Color c = up ? C.Green : C.Faint;
            int w = dot.Width;
            using (var glow = new SolidBrush(Color.FromArgb(up ? 46 : 22, c)))
                e.Graphics.FillEllipse(glow, 0, 0, w, w);
            using (var b = new SolidBrush(c))
                e.Graphics.FillEllipse(b, S(4), S(4), w - S(8), w - S(8));
        }

        // 传入逻辑宽度，内部按 DPI 缩放
        RBtn MakeBtn(string text, Color accent, int logicalW, bool ghost)
        {
            var b = new RBtn
            {
                Text = text,
                Accent = accent,
                Ghost = ghost,
                Size = new Size(S(logicalW), S(38)),
                Margin = new Padding(0),
                Font = new Font("Microsoft YaHei UI", 9.5F, FontStyle.Bold)
            };
            b.Apply();
            switch (text)
            {
                case "启动代理": b.Click += START_Click; break;
                case "停止": b.Click += STOP_Click; break;
                case "测试连接": b.Click += TEST_Click; break;
                case "守护": b.Click += GUARD_Click; break;
                case "WARP 兜底": b.Click += WARP_Click; break;
                case "节点": b.Click += ENG_NODES_Click; break;
                case "更新节点": b.Click += ENG_UPDATE_Click; break;
                case "换SSR节点": b.Click += ENG_SWITCH_Click; break;
            }
            return b;
        }


        void BuildTray()
        {
            tray = new NotifyIcon { Icon = Icon, Text = "VPN-Lab", Visible = true };
            var cm = new ContextMenuStrip { Font = new Font("Microsoft YaHei UI", 9F) };
            cm.Items.Add("显示窗口", null, (s, e) => { Show(); WindowState = FormWindowState.Normal; Activate(); });
            cm.Items.Add(new ToolStripSeparator());
            cm.Items.Add("启动代理", null, (s, e) => { if (!busy) START_Click(null, null); });
            cm.Items.Add("停止代理", null, (s, e) => { if (!busy) STOP_Click(null, null); });
            cm.Items.Add("测试连接", null, (s, e) => { if (!busy) TEST_Click(null, null); });
            cm.Items.Add(new ToolStripSeparator());
            cm.Items.Add("退出", null, (s, e) => Close());
            tray.ContextMenuStrip = cm;
            tray.DoubleClick += (s, e) => { Show(); WindowState = FormWindowState.Normal; Activate(); };
        }

        // ═════════════ 逻辑 ═════════════
        void WriteLog(string s, Color? col = null)
        {
            if (log.InvokeRequired)
            {
                try { log.BeginInvoke(new Action<string, Color?>(WriteLog), s, col); } catch { }
                return;
            }
            log.SelectionStart = log.TextLength;
            log.SelectionLength = 0;
            log.SelectionColor = C.Faint;
            log.AppendText(DateTime.Now.ToString("HH:mm:ss  "));
            log.SelectionColor = col ?? Color.FromArgb(160, 210, 165);
            log.AppendText(s + "\n");
            log.ScrollToCaret();
        }

        bool PortAlive(int p)
        {
            try
            {
                using (var c = new TcpClient())
                {
                    var ar = c.BeginConnect("127.0.0.1", p, null, null);
                    if (!ar.AsyncWaitHandle.WaitOne(260)) return false;
                    c.EndConnect(ar);
                    return true;
                }
            }
            catch { return false; }
        }

        int NodeCount()
        {
            try
            {
                var f = Path.Combine(LAB, @"data\out\prod.json");
                if (!File.Exists(f)) return 0;
                var t = File.ReadAllText(f, Encoding.UTF8);
                int n = 0, i = 0;
                const string pat = "\"tag\": \"n";
                while ((i = t.IndexOf(pat, i, StringComparison.Ordinal)) >= 0) { n++; i += pat.Length; }
                return n;
            }
            catch { return 0; }
        }

        bool ProxyOn()
        {
            try
            {
                using (var k = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(
                    @"Software\Microsoft\Windows\CurrentVersion\Internet Settings"))
                {
                    var v = k.GetValue("ProxyEnable");
                    return v != null && Convert.ToInt32(v) == 1;
                }
            }
            catch { return false; }
        }

        // 上传订阅文件，返回 HTTPS 地址
        string UploadSub()
        {
            // 调用 publish.py（优先 GitHub Gist，地址永久固定）
            var psi = new ProcessStartInfo
            {
                FileName = PY,
                Arguments = "\"" + Path.Combine(LAB, @"core\publish.py") + "\"",
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true,
                WorkingDirectory = LAB,
                StandardOutputEncoding = System.Text.Encoding.UTF8
            };
            psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            psi.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";

            try
            {
                using (var pr = Process.Start(psi))
                {
                    string outp = pr.StandardOutput.ReadToEnd();
                    pr.WaitForExit(150000);
                    if (string.IsNullOrEmpty(outp)) return null;

                    // 优先找 gist 的 sub.txt 地址（行内任意位置）
                    string best = null;
                    foreach (string rawLine in outp.Split('\n'))
                    {
                        string t = rawLine.Trim();
                        int idx = t.IndexOf("https://");
                        if (idx < 0) continue;
                        string u = t.Substring(idx).Trim();
                        // 去掉尾部多余字符
                        int sp = u.IndexOfAny(new char[] { ' ', '\t', '\r' });
                        if (sp > 0) u = u.Substring(0, sp);

                        if (u.Contains("gist.githubusercontent.com") && u.EndsWith("/sub.txt"))
                            return u;   // 最佳：永久 gist 订阅
                        if (best == null && u.Contains("://"))
                            best = u;   // 备选
                    }
                    return best;
                }
            }
            catch { }
            return null;
        }

        // 实时延迟探测（异步，不阻塞 UI）
        void ProbeLatency()
        {
            if (vLatency == null) return;
            bool isXray = curEngine != "ssr";
            int port = isXray ? SOCKS : 1080;

            // 引擎没跑就显示 —
            if (!PortAlive(port))
            {
                vLatency.Text = "—";
                vLatency.ForeColor = C.Faint;
                return;
            }

            if (System.Threading.Interlocked.CompareExchange(ref latBusy, 1, 0) != 0)
                return;   // 上一次还没结束

            Task.Run(() =>
            {
                try
                {
                    var sw = System.Diagnostics.Stopwatch.StartNew();
                    var psi = new ProcessStartInfo
                    {
                        FileName = "curl.exe",
                        Arguments = "-s -m 6 --socks5-hostname 127.0.0.1:" + port
                                    + " -o NUL -w %{time_total} https://www.gstatic.com/generate_204",
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        CreateNoWindow = true
                    };
                    try
                    {
                        using (var pr = Process.Start(psi))
                        {
                            string outp = pr.StandardOutput.ReadToEnd().Trim();
                            pr.WaitForExit(9000);
                            double ms = -1;
                            double.TryParse(outp, System.Globalization.NumberStyles.Float,
                                System.Globalization.CultureInfo.InvariantCulture, out ms);
                            if (ms > 0)
                            {
                                int v = (int)(ms * 1000);
                                BeginInvoke(new Action(() =>
                                {
                                    vLatency.Text = v + " ms";
                                    vLatency.ForeColor = v < 800 ? C.Green
                                                       : v < 2000 ? C.Amber : C.Red;

                                    // 记录历史（保留最近 20 次）
                                    
                                    // 丢包统计
                                    lossTotal++;
                                    UpdateLossLabel();
                                }));
                                return;
                            }
                        }
                    }
                    catch { }

                    BeginInvoke(new Action(() =>
                    {
                        vLatency.Text = "超时";
                        vLatency.ForeColor = C.Red;
                        
                        lossTotal++;
                        lossFail++;
                        UpdateLossLabel();
                    }));
                }
                catch { }
                finally
                {
                    System.Threading.Interlocked.Exchange(ref latBusy, 0);
                }
            });
        }

        void UpdateLossLabel()
        {
            if (vLoss == null) return;
            if (lossTotal == 0)
            {
                vLoss.Text = "—";
                vLoss.ForeColor = C.Faint;
                return;
            }
            double pct = lossFail * 100.0 / lossTotal;
            vLoss.Text = string.Format("{0:F0}%", pct);
            vLoss.ForeColor = pct <= 5 ? C.Green : pct <= 20 ? C.Amber : C.Red;
        }

        void UpdateNet()
        {
            try
            {
                long rx = 0, tx = 0;
                foreach (var ni in NetworkInterface.GetAllNetworkInterfaces())
                {
                    if (ni.OperationalStatus != OperationalStatus.Up) continue;
                    if (ni.NetworkInterfaceType == NetworkInterfaceType.Loopback) continue;
                    var st = ni.GetIPv4Statistics();
                    rx += st.BytesReceived; tx += st.BytesSent;
                }
                if (lastRx > 0 && vNet != null)
                {
                    double dr = Math.Max(0, (rx - lastRx) / 1024.0);
                    double dt2 = Math.Max(0, (tx - lastTx) / 1024.0);
                    if (dr >= 1024)
                        vNet.Text = string.Format("↓{0:F1}M ↑{1:N0}K", dr / 1024, dt2);
                    else
                        vNet.Text = string.Format("↓{0:N0}K ↑{1:N0}K", dr, dt2);
                    vNet.ForeColor = dr > 0 || dt2 > 0 ? C.Cyan : C.Faint;
                }
                lastRx = rx; lastTx = tx;
            }
            catch { }
        }

        void RefreshStatus()
        {
            if (busy) return;
            // 按当前引擎检测对应端口
            bool isXray = curEngine != "ssr";
            int port = isXray ? SOCKS : 1080;
            bool up = PortAlive(port);
            dot.Invalidate();
            bool px = ProxyOn();

            // 三态：完全停止 / 引擎运行但代理未开 / 完全生效
            if (up && px)
            {
                // 状态3：引擎在跑 + 系统代理已开 = 完全生效
                lblState.Text = "已连接";
                lblState.ForeColor = C.Green;
                lblSub.Text = isXray
                    ? string.Format("Xray    SOCKS5 127.0.0.1:{0}      HTTP 127.0.0.1:{1}", SOCKS, HTTPP)
                    : "SSR     SOCKS5 127.0.0.1:1080";
                btnStart.Enabled = false;
                btnStop.Enabled = true;
                tray.Text = "VPN-Lab  已连接 (" + (isXray ? "Xray" : "SSR") + ")";
            }
            else if (up && !px)
            {
                // 状态2：引擎在跑但系统代理没开 —— 按钮必须可用，否则死锁
                lblState.Text = "引擎运行";
                lblState.ForeColor = C.Amber;
                lblSub.Text = (isXray ? "Xray" : "SSR") + " 已启动，但系统代理未开启 → 点「启动代理」启用";
                btnStart.Enabled = true;          // 关键：允许点，点了会开代理
                btnStop.Enabled = true;           // 也允许停掉
                tray.Text = "VPN-Lab  引擎运行(代理未开)";
            }
            else
            {
                // 状态1：完全停止
                lblState.Text = "未连接";
                lblState.ForeColor = C.Dim;
                lblSub.Text = "点击「启动代理」建立连接";
                btnStart.Enabled = true;
                btnStop.Enabled = false;
                tray.Text = "VPN-Lab  未连接";
            }

            int nc = NodeCount();
            vNode.Text = nc > 0 ? nc.ToString() : "—";
            vNode.ForeColor = nc > 0 ? C.Text : C.Dim;

            vProxy.Text = px ? "开" : "关";
            vProxy.ForeColor = px ? C.Green : C.Dim;

            vGuard.Text = guardOn ? "运行" : "停";
            vGuard.ForeColor = guardOn ? C.Purple : C.Dim;

            // 按钮固定尺寸：文字变化不改变布局，高度与其他按钮一致
            btnGuard.Text = guardOn ? "停止守护" : "守护";
            btnGuard.Ghost = !guardOn;
            // 尺寸固定，不随状态变化（避免跳动）
            btnGuard.Apply();
        }

        void SetBusy(bool b)
        {
            busy = b;
            foreach (var x in new[] { btnStart, btnStop, btnTest, btnWarp })
                x.Enabled = !b;
            UseWaitCursor = b;
            if (!b) RefreshStatus();
        }

        Task<int> RunPy(string script, string args)
        {
            return Task.Run(() =>
            {
                try
                {
                    var psi = new ProcessStartInfo
                    {
                        FileName = PY,
                        Arguments = "-u \"" + Path.Combine(LAB, script) + "\" " + (args ?? ""),
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        CreateNoWindow = true,
                        StandardOutputEncoding = Encoding.UTF8,
                        StandardErrorEncoding = Encoding.UTF8,
                        WorkingDirectory = LAB
                    };
                    psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                    psi.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
                    using (var p = Process.Start(psi))
                    {
                        p.OutputDataReceived += (s, e) =>
                        {
                            if (e.Data == null) return;
                            var t = e.Data.Trim();
                            if (t.Length == 0) return;
                            WriteLog("  " + t, LogColor(t));
                        };
                        p.ErrorDataReceived += (s, e) =>
                        {
                            if (e.Data == null) return;
                            var t = e.Data.Trim();
                            if (t.Length == 0) return;
                            if (t.Contains("Warning") || t.Contains("deprecated")) return;
                            WriteLog("  " + t, C.Amber);
                        };
                        p.BeginOutputReadLine();
                        p.BeginErrorReadLine();
                        p.WaitForExit();
                        return p.ExitCode;
                    }
                }
                catch (Exception ex)
                {
                    WriteLog("调用失败: " + ex.Message, C.Red);
                    return -1;
                }
            });
        }

        Color LogColor(string t)
        {
            if (t.StartsWith("✅") || t.Contains(" 200 ") || t.Contains(" 204 ")) return C.Green;
            if (t.StartsWith("❌") || t.Contains(" 000 ")) return C.Red;
            if (t.Contains("══") || t.Contains("────")) return C.Blue;
            if (t.Contains("失败") || t.Contains("错误")) return C.Red;
            return Color.FromArgb(155, 200, 155);
        }

        void SetSystemProxy(bool on)
        {
            try
            {
                using (var k = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(
                    @"Software\Microsoft\Windows\CurrentVersion\Internet Settings", true))
                {
                    if (on)
                    {
                        // 关键：端口跟随当前引擎，不能硬编码
                        bool isXray = curEngine != "ssr";

                        // 安全闸门：目标端口必须真的在监听，否则绝不开代理
                        int probePort = isXray ? SOCKS : 1080;
                        if (!PortAlive(probePort))
                        {
                            WriteLog("⚠ 端口 " + probePort + " 未监听，拒绝开启系统代理（防止断网）", C.Red);
                            return;
                        }

                        string srv;
                        if (isXray)
                        {
                            srv = string.Format(
                                "http=127.0.0.1:{0};https=127.0.0.1:{0};socks=127.0.0.1:{1}",
                                HTTPP, SOCKS);
                        }
                        else
                        {
                            // SSR 只有一个 socks5 端口，http/https 也指向它
                            srv = "http=127.0.0.1:1080;https=127.0.0.1:1080;socks=127.0.0.1:1080";
                        }
                        k.SetValue("ProxyEnable", 1, Microsoft.Win32.RegistryValueKind.DWord);
                        k.SetValue("ProxyServer", srv);
                        k.SetValue("ProxyOverride", "<local>;127.*;10.*;172.16.*;192.168.*");
                        WriteLog("系统代理已开启 → " + srv, C.Green);
                    }
                    else
                    {
                        k.SetValue("ProxyEnable", 0, Microsoft.Win32.RegistryValueKind.DWord);
                        k.SetValue("ProxyServer", "");
                        WriteLog("系统代理已关闭", C.Dim);
                    }
                }
                InternetSetOption(IntPtr.Zero, 39, IntPtr.Zero, 0);
                InternetSetOption(IntPtr.Zero, 37, IntPtr.Zero, 0);
            }
            catch (Exception ex) { WriteLog("系统代理设置失败: " + ex.Message, C.Red); }
        }

        // ═══ 引擎控制 ═══
        Task<int> RunEngine(string args)
        {
            return Task.Run(() =>
            {
                try
                {
                    var psi = new ProcessStartInfo
                    {
                        FileName = PY,
                        Arguments = "-u \"" + Path.Combine(LAB, @"core\engine.py") + "\" " + (args ?? ""),
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        CreateNoWindow = true,
                        StandardOutputEncoding = Encoding.UTF8,
                        StandardErrorEncoding = Encoding.UTF8,
                        WorkingDirectory = LAB
                    };
                    psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                    psi.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
                    using (var p = Process.Start(psi))
                    {
                        p.OutputDataReceived += (s2, e) =>
                        {
                            if (e.Data == null) return;
                            var t = e.Data.Trim();
                            if (t.Length == 0) return;
                            WriteLog("  " + t, LogColor(t));
                        };
                        p.ErrorDataReceived += (s2, e) =>
                        {
                            if (e.Data == null) return;
                            var t = e.Data.Trim();
                            if (t.Length == 0) return;
                            if (t.Contains("deprecated")) return;
                            WriteLog("  " + t, C.Amber);
                        };
                        p.BeginOutputReadLine();
                        p.BeginErrorReadLine();
                        p.WaitForExit();
                        return p.ExitCode;
                    }
                }
                catch (Exception ex)
                {
                    WriteLog("引擎调用失败: " + ex.Message, C.Red);
                    return -1;
                }
            });
        }

        void RefreshEngineButtons()
        {
            if (pnlEngine != null) pnlEngine.Invalidate();
            bool isXray = curEngine == "xray";
            if (btnEngSwitch != null) btnEngSwitch.Enabled = !isXray;
            if (lblEng != null)
            {
                lblEng.Text = isXray ? "leastPing 自动选优" : "手动选择节点";
                lblEng.Location = new Point(S(496), S(19));
            }
        }

        // 弹出引擎选择菜单
        void ShowEngineMenu()
        {
            // 完全自绘的弹出面板（ContextMenuStrip 的方角改不掉）
            var pop = new Form
            {
                FormBorderStyle = FormBorderStyle.None,
                ShowInTaskbar = false,
                StartPosition = FormStartPosition.Manual,
                BackColor = Color.FromArgb(50, 53, 65),
                Size = new Size(pnlEngine.Width, S(78)),
                TopMost = true
            };
            int rowH = S(39);
            pop.Paint += (s2, e2) =>
            {
                int pw = pop.Width;
                var g2 = e2.Graphics;
                g2.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                using (var path = Draw.RoundRect(new Rectangle(0, 0, pw - 1, pop.Height - 1), 9))
                {
                    using (var b = new SolidBrush(Color.FromArgb(50, 53, 65)))
                        g2.FillPath(b, path);
                    using (var pen = new Pen(Color.FromArgb(72, 76, 92), 1f))
                        g2.DrawPath(pen, path);
                }
                // 分隔线
                using (var pen = new Pen(Color.FromArgb(66, 70, 84), 1f))
                    g2.DrawLine(pen, S(10), rowH, pw - S(10), rowH);

                // 两个选项，居中对齐
                TextRenderer.DrawText(g2, "Xray",
                    new Font("Microsoft YaHei UI", 10F, FontStyle.Bold),
                    new Rectangle(0, 0, pw, rowH),
                    curEngine == "xray" ? C.Green : Color.FromArgb(180, 200, 190),
                    TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter
                    | TextFormatFlags.NoPadding);
                TextRenderer.DrawText(g2, "SSR",
                    new Font("Microsoft YaHei UI", 10F, FontStyle.Bold),
                    new Rectangle(0, rowH, pw, rowH),
                    curEngine == "ssr" ? C.Purple : Color.FromArgb(190, 180, 210),
                    TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter
                    | TextFormatFlags.NoPadding);
            };

            // 点击命中
            pop.MouseClick += async (s2, e2) =>
            {
                int idx = e2.Y / rowH;
                pop.Close();
                if (idx == 0 && curEngine != "xray") await SwitchEngine("xray");
                else if (idx == 1 && curEngine != "ssr") await SwitchEngine("ssr");
            };

            // 定位到下拉框正下方
            var pt = pnlEngine.PointToScreen(new Point(0, pnlEngine.Height));
            pop.Location = pt;
            pop.Deactivate += (s2, e2) => { try { pop.Close(); } catch { } };
            pop.Show();
        }

        async Task SwitchEngine(string want)
        {
            SetBusy(true);
            string fromName = curEngine == "xray" ? "Xray" : "SSR";
            string toName = want == "xray" ? "Xray" : "SSR";
            WriteLog("──── 切换引擎 " + fromName + " → " + toName + " ────",
                     want == "xray" ? C.Green : C.Purple);

            // 1) 记住切换前的代理状态
            bool wasProxyOn = ProxyOn();
            WriteLog("  切换前系统代理: " + (wasProxyOn ? "开" : "关"), C.Faint);

            // 2) 先关系统代理，避免切到一半流量打到已停的旧端口
            if (wasProxyOn)
            {
                SetSystemProxy(false);
                WriteLog("  已关闭系统代理（防止切换窗口期断网）", C.Faint);
            }

            // 3) 切换引擎标识（只写状态，不启动）
            await RunEngine("engine " + want);
            curEngine = want;

            // 4) 仅当切换前代理是开着的，才启动新引擎并恢复代理
            //    切换前关着 -> 只切换标识，保持停止状态
            if (wasProxyOn)
            {
                await RunEngine("start");
                await Task.Delay(600);
                SetSystemProxy(true);
                WriteLog("  已恢复系统代理", C.Faint);
            }
            else
            {
                WriteLog("  切换前代理未开启，保持停止状态（点「启动代理」才会连接）", C.Faint);
            }

            RefreshEngineButtons();
            SetBusy(false);
        }

        void LoadEngine()
        {
            try
            {
                var f = Path.Combine(LAB, @"data\out\engine.json");
                if (File.Exists(f))
                {
                    var t = File.ReadAllText(f, Encoding.UTF8);
                    int i = t.IndexOf("\"engine\"");
                    if (i >= 0)
                    {
                        int q1 = t.IndexOf('"', t.IndexOf(':', i));
                        int q2 = t.IndexOf('"', q1 + 1);
                        if (q1 > 0 && q2 > q1)
                            curEngine = t.Substring(q1 + 1, q2 - q1 - 1);
                    }
                }
            }
            catch { }
            RefreshEngineButtons();
            RefreshModeButton();   // 初始化时同步模式显示
        }

        async void ENG_NODES_Click(object sender, EventArgs e)
        {
            if (busy) return;
            SetBusy(true);
            WriteLog("──── " + (curEngine == "xray" ? "Xray" : "SSR") + " 节点列表 ────", C.Blue);
            await RunEngine("list");
            SetBusy(false);
        }

        async void ENG_UPDATE_Click(object sender, EventArgs e)
        {
            if (busy) return;
            SetBusy(true);

            WriteLog("════ 更新节点 ════", C.Amber);
            WriteLog("  从云端同步（不在本地重复探测）", C.Faint);

            // 1) 触发云端 Action
            WriteLog("  [1/3] 触发云端更新...", C.Faint);
            bool triggered = await Task.Run(() => TriggerCloudUpdate());
            if (triggered)
                WriteLog("    ✅ 云端任务已提交", C.Green);
            else
                WriteLog("    ⚠ 触发失败，尝试直接下载现有产物", C.Amber);

            // 2) 等待云端完成并下载
            if (triggered)
            {
                WriteLog("  [2/3] 等待云端完成（5-15 分钟，可继续用当前节点）...", C.Faint);
                await Task.Run(() => WaitCloudUpdate());
            }

            WriteLog("  [3/3] 下载配置...", C.Faint);
            string result = await Task.Run(() => SyncFromCloud());

            if (!string.IsNullOrEmpty(result))
            {
                foreach (string line in result.Split('\n'))
                {
                    string t = line.Trim();
                    if (t.Length > 0) WriteLog("    " + t, C.Faint);
                }
                WriteLog("════ 同步完成 ════", C.Green);

                // 询问是否重启代理
                if (ProxyOn())
                {
                    WriteLog("  代理运行中，需要重启才能用新节点", C.Amber);
                    WriteLog("  点「停止」→「启动代理」即可", C.Faint);
                }
            }
            else
            {
                WriteLog("  ⚠ 同步失败，继续使用当前节点", C.Amber);
            }

            SetBusy(false);
        }

        // 触发 GitHub Actions 更新
        bool TriggerCloudUpdate()
        {
            try
            {
                string tokFile = Path.Combine(LAB, @"data\out\github-token.txt");
                if (!File.Exists(tokFile)) return false;
                string token = File.ReadAllText(tokFile).Trim();
                if (token.Length < 20) return false;

                string tmp = Path.Combine(Path.GetTempPath(),
                                          "vd_" + Guid.NewGuid().ToString("N") + ".json");
                File.WriteAllText(tmp, "{\"ref\":\"main\"}",
                                  new UTF8Encoding(false));

                var psi = new ProcessStartInfo
                {
                    FileName = "curl.exe",
                    Arguments = "-s -o NUL -w \"%{http_code}\" -m 30 -X POST " +
                        "-H \"Authorization: token " + token + "\" " +
                        "-H \"User-Agent: vpn-lab\" " +
                        "-H \"Accept: application/vnd.github+json\" " +
                        "-H \"Content-Type: application/json\" " +
                        "--data-binary \"@" + tmp + "\" " +
                        "\"https://api.github.com/repos/hzmz/vpnlab/actions/workflows/update.yml/dispatches\"",
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    CreateNoWindow = true
                };

                using (var pr = Process.Start(psi))
                {
                    string code = (pr.StandardOutput.ReadToEnd() ?? "").Trim();
                    pr.WaitForExit(40000);
                    try { File.Delete(tmp); } catch { }
                    return code == "204";
                }
            }
            catch { return false; }
        }

        // 轮询等待 Action 完成
        void WaitCloudUpdate()
        {
            try
            {
                string tokFile = Path.Combine(LAB, @"data\out\github-token.txt");
                if (!File.Exists(tokFile)) return;
                string token = File.ReadAllText(tokFile).Trim();

                var psi = new ProcessStartInfo
                {
                    FileName = PY,
                    Arguments = "-c \"import json,time,urllib.request as u;" +
                        "h={'Authorization':'token " + token + "','User-Agent':'v','Accept':'application/vnd.github+json'};" +
                        "url='https://api.github.com/repos/hzmz/vpnlab/actions/runs?per_page=1';" +
                        "t=time.time();" +
                        "exec('while time.time()-t<1500:\n'+" +
                        "' try:\n'+" +
                        "'  r=json.loads(u.urlopen(u.Request(url,headers=h),timeout=30).read());\n'+" +
                        "'  s=r[\"workflow_runs\"][0][\"status\"];\n'+" +
                        "'  print(s,flush=True);\n'+" +
                        "'  if s==\"completed\": break\n'+" +
                        "' except Exception: pass\n'+" +
                        "' time.sleep(15)')" + "\"",
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    CreateNoWindow = true,
                    WorkingDirectory = LAB,
                    StandardOutputEncoding = Encoding.UTF8
                };
                psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

                using (var pr = Process.Start(psi))
                {
                    string prev = "";
                    string line;
                    while ((line = pr.StandardOutput.ReadLine()) != null)
                    {
                        line = line.Trim();
                        if (line.Length > 0 && line != prev)
                        {
                            prev = line;
                            WriteLog("    云端: " + line, C.Faint);
                        }
                    }
                    pr.WaitForExit(1500000);
                }
            }
            catch { }
        }

        // 下载云端产物
        string SyncFromCloud()
        {
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = PY,
                    Arguments = "\"" + Path.Combine(LAB, @"core\sync_from_cloud.py") + "\"",
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true,
                    WorkingDirectory = LAB,
                    StandardOutputEncoding = Encoding.UTF8
                };
                psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                psi.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";

                using (var pr = Process.Start(psi))
                {
                    string outp = pr.StandardOutput.ReadToEnd();
                    pr.WaitForExit(180000);
                    return pr.ExitCode == 0 ? (outp ?? "") : null;
                }
            }
            catch { return null; }
        }


        async void ENG_SWITCH_Click(object sender, EventArgs e)
        {
            if (busy) return;
            if (curEngine == "xray")
            {
                WriteLog("Xray 由 leastPing 自动选优，无需手动切换", C.Faint);
                return;
            }
            SetBusy(true);
            WriteLog("──── SSR 节点列表 ────", C.Cyan);
            await RunEngine("list");
            WriteLog("  在下方输入序号可切换：engine.py switch <序号>", C.Faint);
            SetBusy(false);
        }


async void MODE_Click(object sender, EventArgs e)
        {
            if (busy) return;
            // 二态切换：smart <-> global
            string next = curMode == "smart" ? "global" : "smart";
            string label = next == "smart" ? "智能分流" : "全局代理";

            SetBusy(true);
            WriteLog("──── 代理模式 → " + label + " ────", C.Blue);
            await RunEngine("mode " + next);
            curMode = next;
            RefreshModeButton();
            SetBusy(false);
            await Task.Delay(300);
            SetBusy(true);
            await RunPy(@"tools\vcli.py", "test");
            SetBusy(false);
        }

        void RefreshModeButton()
        {
            if (btnMode == null) return;
            // 按钮固定显示动作名，当前模式在旁边的标签上
            btnMode.Text = "切换模式";
            btnMode.Accent = curMode == "smart" ? C.Blue : C.Amber;
            btnMode.Apply();
            if (lblMode != null)
            {
                lblMode.Text = curMode == "smart" ? "智能" : "全局";
                lblMode.ForeColor = curMode == "smart" ? C.Green : C.Amber;
            }
        }

        async void START_Click(object sender, EventArgs e)
        {
            if (busy) return;
            SetBusy(true);
            WriteLog("──── 启动代理 (" + (curEngine == "ssr" ? "SSR" : "Xray") + ") ────", C.Blue);
            await RunEngine("start");
            SetSystemProxy(true);
            SetBusy(false);
            await Task.Delay(250);
            SetBusy(true);
            await RunEngine("test");
            SetBusy(false);
        }

        async void STOP_Click(object sender, EventArgs e)
        {
            if (busy) return;
            SetBusy(true);
            WriteLog("──── 停止代理 ────", C.Blue);
            // 顺序很重要：先关系统代理，再停引擎，避免中间态断网
            SetSystemProxy(false);
            await RunEngine("stop");
            SetBusy(false);
        }

        async void TEST_Click(object sender, EventArgs e)
        {
            if (busy) return;
            SetBusy(true);
            WriteLog("──── 测试连接 ────", C.Blue);
            await RunEngine("test");
            SetBusy(false);
        }

        async void UPDATE_Click(object sender, EventArgs e)
        {
            if (busy) return;

            SetBusy(true);
            WriteLog("════════ 开始更新节点（约 3-4 分钟，期间代理会短暂中断） ════════", C.Amber);

            WriteLog("[1/6] 下载订阅源", C.Dim);
            await RunPy(@"core\fetch_subs.py", "");
            WriteLog("[2/6] 解析节点", C.Dim);
            await RunPy(@"core\parse_subs.py", "");
            await RunPy(@"core\parse_clash.py", "");
            WriteLog("[3/6] TCP 可达性探测", C.Dim);
            await RunPy(@"core\probe_tcp.py", "");
            WriteLog("[4/6] 真实代理验证", C.Dim);
            await RunPy(@"core\fast_probe.py", "0 72 4");
            WriteLog("[5/6] 合并节点池", C.Dim);
            await RunPy(@"core\merge_pool.py", "");
            WriteLog("[6/6] 重建配置并重启", C.Dim);
            await RunPy(@"core\build_prod.py", "");
            await RunPy(@"tools\vcli.py", "stop");
            await RunPy(@"tools\vcli.py", "start");

            WriteLog("════════ 更新完成 ════════", C.Green);
            SetBusy(false);
            await Task.Delay(250);
            SetBusy(true);
            await RunPy(@"tools\vcli.py", "test");
            SetBusy(false);
        }

        async void GUARD_Click(object sender, EventArgs e)
        {
            if (guardOn)
            {
                try { if (guardProc != null && !guardProc.HasExited) guardProc.Kill(); } catch { }
                guardProc = null; guardOn = false;
                WriteLog("守护已停止", C.Dim);
                RefreshStatus();
                return;
            }

            WriteLog("──── 守护模式（每 5 分钟自动检测，断了自动修复）────", C.Purple);
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = PY,
                    Arguments = "\"" + Path.Combine(LAB, @"tools\guardian.py") + "\"",
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true,
                    StandardOutputEncoding = Encoding.UTF8,
                    WorkingDirectory = LAB
                };
                psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                guardProc = Process.Start(psi);
                guardProc.OutputDataReceived += (s, ev) =>
                {
                    if (ev.Data != null && ev.Data.Trim().Length > 0) WriteLog("  " + ev.Data, C.Purple);
                };
                guardProc.ErrorDataReceived += (s, ev) =>
                {
                    if (ev.Data != null && ev.Data.Trim().Length > 0) WriteLog("  " + ev.Data, C.Amber);
                };
                guardProc.BeginOutputReadLine();
                guardProc.BeginErrorReadLine();
                guardProc.EnableRaisingEvents = true;
                var gp = guardProc;
                guardProc.Exited += (s, ev) =>
                {
                    try
                    {
                        BeginInvoke(new Action(() =>
                        {
                            if (ReferenceEquals(gp, guardProc))
                            {
                                guardOn = false; guardProc = null;
                                WriteLog("守护进程已退出", C.Dim);
                                RefreshStatus();
                            }
                        }));
                    }
                    catch { }
                };
                guardOn = true;
                RefreshStatus();
            }
            catch (Exception ex) { WriteLog("守护启动失败: " + ex.Message, C.Red); }
            await Task.Delay(30);
        }

        async void WARP_Click(object sender, EventArgs e)
        {
            if (busy) return;
            SetBusy(true);
            WriteLog("──── WARP ────", C.Cyan);

            // 服务设为手动启动，先确保它在跑（需提权）
            bool svcUp = await Task.Run(() => EnsureWarpService());
            if (!svcUp)
            {
                WriteLog("WARP 服务未能启动，操作取消", C.Red);
                SetBusy(false);
                return;
            }

            string st = await Task.Run(() => RunExe(WARPC, "status"));
            // 注意：不能用 Contains("Connected")，因为 "Disconnected" 也含该子串
            bool conn = st.IndexOf("Status update: Connected", StringComparison.OrdinalIgnoreCase) >= 0;
            WriteLog(conn ? "断开 WARP" : "连接 WARP", C.Dim);
            await Task.Run(() => RunExe(WARPC, conn ? "disconnect" : "connect"));
            await Task.Delay(conn ? 2000 : 7000);
            string st2 = await Task.Run(() => RunExe(WARPC, "status"));
            WriteLog("状态  " + (st2.Trim().Length > 0 ? st2.Trim().Replace("\r", "").Replace("\n", " ") : "无响应"), C.Cyan);
            SetBusy(false);
        }

        // 确保 CloudflareWARP 服务在运行；未运行则以管理员权限拉起
        bool EnsureWarpService()
        {
            try
            {
                var sc = System.ServiceProcess.ServiceController.GetServices();
                bool running = false;
                foreach (var s in sc)
                {
                    if (s.ServiceName == "CloudflareWARP")
                    {
                        running = (s.Status == System.ServiceProcess.ServiceControllerStatus.Running);
                        s.Dispose();
                        break;
                    }
                }
                if (running) return true;

                WriteLog("WARP 服务未运行，正在拉起（需管理员授权）", C.Amber);
                var psi = new ProcessStartInfo
                {
                    FileName = "cmd.exe",
                    Arguments = "/c sc start CloudflareWARP",
                    UseShellExecute = true,
                    Verb = "runas",
                    WindowStyle = ProcessWindowStyle.Hidden
                };
                var p = Process.Start(psi);
                p.WaitForExit(20000);
                System.Threading.Thread.Sleep(3500);

                foreach (var s in System.ServiceProcess.ServiceController.GetServices())
                {
                    if (s.ServiceName == "CloudflareWARP")
                    {
                        bool ok = (s.Status == System.ServiceProcess.ServiceControllerStatus.Running);
                        s.Dispose();
                        return ok;
                    }
                }
                return false;
            }
            catch (Exception ex)
            {
                WriteLog("服务启动失败: " + ex.Message, C.Red);
                return false;
            }
        }

        string RunExe(string file, string args)
        {
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = file,
                    Arguments = args,
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true
                };
                using (var p = Process.Start(psi))
                {
                    string o = p.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
                    p.WaitForExit(15000);
                    return o;
                }
            }
            catch (Exception ex) { return "ERR: " + ex.Message; }
        }

        protected override void OnResize(EventArgs e)
        {
            if (WindowState == FormWindowState.Minimized) Hide();
            base.OnResize(e);
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            // 退出清理顺序很重要：
            // 1) 先关系统代理（否则停引擎后系统会断网）
            // 2) 再停守护进程
            // 3) 最后停引擎（Xray / SSR 都要停）
            try { SetSystemProxy(false); } catch { }

            if (guardProc != null && !guardProc.HasExited)
            {
                try { guardProc.Kill(); } catch { }
                try { guardProc.WaitForExit(3000); } catch { }
                guardProc = null;
            }

            // 关键：同步停掉引擎，确保进程不残留
            try { StopAllEngines(); } catch { }

            if (tray != null) { tray.Visible = false; tray.Dispose(); }
            base.OnFormClosing(e);
        }

        // 停掉所有代理引擎（不依赖 Python，直接杀进程 + 清代理 + 停服务）
        void StopAllEngines()
        {
            // 1) 清系统代理
            try
            {
                using (var k = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(
                    @"Software\Microsoft\Windows\CurrentVersion\Internet Settings", true))
                {
                    k.SetValue("ProxyEnable", 0, Microsoft.Win32.RegistryValueKind.DWord);
                    k.SetValue("ProxyServer", "");
                }
                InternetSetOption(IntPtr.Zero, 39, IntPtr.Zero, 0);
                InternetSetOption(IntPtr.Zero, 37, IntPtr.Zero, 0);
            }
            catch { }

            // 2) 杀 Xray
            try
            {
                foreach (var pr in Process.GetProcessesByName("xray"))
                {
                    try { pr.Kill(); pr.WaitForExit(2000); } catch { }
                }
            }
            catch { }

            // 3) 杀 ShadowsocksR（进程名形如 ShadowsocksR-dotnet4.0）
            try
            {
                foreach (var pr in Process.GetProcesses())
                {
                    try
                    {
                        if (pr.ProcessName.StartsWith("ShadowsocksR", StringComparison.OrdinalIgnoreCase)
                            || pr.ProcessName.StartsWith("Shadowsocks", StringComparison.OrdinalIgnoreCase))
                        {
                            pr.Kill();
                            pr.WaitForExit(2000);
                        }
                    }
                    catch { }
                }
            }
            catch { }

            // 4) 尝试通过 engine.py 优雅停止（服务需要的话）
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = PY,
                    Arguments = "\"" + Path.Combine(LAB, @"core\engine.py") + "\" stop",
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WorkingDirectory = LAB
                };
                psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                using (var pr = Process.Start(psi))
                {
                    pr.WaitForExit(6000);
                }
            }
            catch { }
        }
    }
}