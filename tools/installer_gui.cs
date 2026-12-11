using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

static class InstallerProgram
{
    [DllImport("user32.dll")]
    private static extern bool SetProcessDPIAware();

    [STAThread]
    static void Main()
    {
        try { SetProcessDPIAware(); } catch { }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new SetupForm());
    }
}

public class SetupForm : Form
{
    private TextBox txtPath;
    private CheckBox chkDesktop;
    private CheckBox chkStartMenu;
    private CheckBox chkStartup;
    private CheckBox chkLaunch;
    private Button btnInstall;
    private Button btnBrowse;
    private ProgressBar progress;
    private Label lblStatus;

    private int S(int px, float scale) { return (int)Math.Round(px * scale); }

    public SetupForm()
    {
        float dpiScale = 1.0f;
        using (Graphics g = this.CreateGraphics())
        {
            dpiScale = Math.Max(1.0f, g.DpiX / 96.0f);
        }

        this.Text = "Desktop Cat Sanctuary — Setup";
        this.ClientSize = new Size(S(540, dpiScale), S(410, dpiScale));
        this.MinimumSize = new Size(S(520, dpiScale), S(410, dpiScale));
        this.FormBorderStyle = FormBorderStyle.Sizable;
        this.MaximizeBox = true;
        this.StartPosition = FormStartPosition.CenterScreen;
        this.BackColor = Color.FromArgb(18, 22, 33);
        this.ForeColor = Color.FromArgb(241, 245, 249);
        this.Font = new Font("Segoe UI", 9.5f);

        Icon appIcon = LoadEmbeddedIcon();
        if (appIcon != null) this.Icon = appIcon;

        // Header Panel
        Panel header = new Panel();
        header.BackColor = Color.FromArgb(27, 34, 52);
        header.Bounds = new Rectangle(0, 0, S(540, dpiScale), S(88, dpiScale));
        header.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        this.Controls.Add(header);

        if (appIcon != null)
        {
            PictureBox pic = new PictureBox();
            pic.Bounds = new Rectangle(S(20, dpiScale), S(16, dpiScale), S(56, dpiScale), S(56, dpiScale));
            pic.SizeMode = PictureBoxSizeMode.Zoom;
            pic.Image = new Icon(appIcon, new Size(64, 64)).ToBitmap();
            header.Controls.Add(pic);
        }

        Label title = new Label();
        title.Text = "Desktop Cat Sanctuary";
        title.Font = new Font("Segoe UI Semibold", 14f, FontStyle.Bold);
        title.ForeColor = Color.FromArgb(245, 158, 66);
        title.Bounds = new Rectangle(S(88, dpiScale), S(15, dpiScale), S(430, dpiScale), S(34, dpiScale));
        header.Controls.Add(title);

        Label sub = new Label();
        sub.Text = "4 Interactive Windows Desktop Cats (No Python Required)";
        sub.Font = new Font("Segoe UI", 9.5f);
        sub.ForeColor = Color.FromArgb(148, 163, 184);
        sub.Bounds = new Rectangle(S(90, dpiScale), S(50, dpiScale), S(430, dpiScale), S(26, dpiScale));
        header.Controls.Add(sub);

        // Install directory
        Label lblDir = new Label();
        lblDir.Text = "Install Location:";
        lblDir.ForeColor = Color.FromArgb(203, 213, 225);
        lblDir.Bounds = new Rectangle(S(24, dpiScale), S(104, dpiScale), S(300, dpiScale), S(24, dpiScale));
        this.Controls.Add(lblDir);

        string defaultDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            @"Programs\DesktopCatSanctuary"
        );

        txtPath = new TextBox();
        txtPath.Text = defaultDir;
        txtPath.BackColor = Color.FromArgb(15, 20, 32);
        txtPath.ForeColor = Color.White;
        txtPath.BorderStyle = BorderStyle.FixedSingle;
        txtPath.Bounds = new Rectangle(S(24, dpiScale), S(130, dpiScale), S(396, dpiScale), S(28, dpiScale));
        txtPath.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        this.Controls.Add(txtPath);

        btnBrowse = new Button();
        btnBrowse.Text = "Browse...";
        btnBrowse.FlatStyle = FlatStyle.Flat;
        btnBrowse.BackColor = Color.FromArgb(40, 52, 79);
        btnBrowse.ForeColor = Color.White;
        btnBrowse.FlatAppearance.BorderColor = Color.FromArgb(60, 76, 112);
        btnBrowse.Bounds = new Rectangle(S(428, dpiScale), S(128, dpiScale), S(88, dpiScale), S(30, dpiScale));
        btnBrowse.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        btnBrowse.Click += OnBrowse;
        this.Controls.Add(btnBrowse);

        // Options
        chkDesktop = MakeCheck("Create Desktop shortcut", S(24, dpiScale), S(174, dpiScale), S(480, dpiScale), S(26, dpiScale), true);
        chkStartMenu = MakeCheck("Create Start Menu shortcut", S(24, dpiScale), S(204, dpiScale), S(480, dpiScale), S(26, dpiScale), true);
        chkStartup = MakeCheck("Launch cats automatically when Windows starts", S(24, dpiScale), S(234, dpiScale), S(480, dpiScale), S(26, dpiScale), false);
        chkLaunch = MakeCheck("Launch Desktop Cat Sanctuary when setup finishes", S(24, dpiScale), S(264, dpiScale), S(480, dpiScale), S(26, dpiScale), true);

        progress = new ProgressBar();
        progress.Bounds = new Rectangle(S(24, dpiScale), S(306, dpiScale), S(492, dpiScale), S(20, dpiScale));
        progress.Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right;
        progress.Style = ProgressBarStyle.Continuous;
        this.Controls.Add(progress);

        lblStatus = new Label();
        lblStatus.Text = "Ready to install.";
        lblStatus.ForeColor = Color.FromArgb(148, 163, 184);
        lblStatus.Bounds = new Rectangle(S(24, dpiScale), S(334, dpiScale), S(330, dpiScale), S(26, dpiScale));
        this.Controls.Add(lblStatus);

        btnInstall = new Button();
        btnInstall.Text = "Install Now";
        btnInstall.Font = new Font("Segoe UI Semibold", 10f, FontStyle.Bold);
        btnInstall.FlatStyle = FlatStyle.Flat;
        btnInstall.BackColor = Color.FromArgb(37, 99, 235);
        btnInstall.ForeColor = Color.White;
        btnInstall.FlatAppearance.BorderSize = 0;
        btnInstall.Bounds = new Rectangle(S(366, dpiScale), S(346, dpiScale), S(150, dpiScale), S(40, dpiScale));
        btnInstall.Anchor = AnchorStyles.Bottom | AnchorStyles.Right;
        btnInstall.Cursor = Cursors.Hand;
        btnInstall.Click += OnInstall;
        this.Controls.Add(btnInstall);
    }

    private CheckBox MakeCheck(string text, int x, int y, int w, int h, bool isChecked)
    {
        CheckBox cb = new CheckBox();
        cb.Text = text;
        cb.Checked = isChecked;
        cb.ForeColor = Color.FromArgb(226, 232, 240);
        cb.Bounds = new Rectangle(x, y, w, h);
        this.Controls.Add(cb);
        return cb;
    }

    private Icon LoadEmbeddedIcon()
    {
        try
        {
            Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("AppIcon");
            if (s != null) return new Icon(s);
        }
        catch { }
        return null;
    }

    private void OnBrowse(object sender, EventArgs e)
    {
        using (FolderBrowserDialog dlg = new FolderBrowserDialog())
        {
            dlg.Description = "Choose where to install Desktop Cat Sanctuary:";
            dlg.SelectedPath = txtPath.Text;
            if (dlg.ShowDialog(this) == DialogResult.OK)
            {
                txtPath.Text = Path.Combine(dlg.SelectedPath, "DesktopCatSanctuary");
            }
        }
    }

    private void OnInstall(object sender, EventArgs e)
    {
        string targetDir = txtPath.Text.Trim();
        if (string.IsNullOrEmpty(targetDir)) return;

        btnInstall.Enabled = false;
        btnBrowse.Enabled = false;
        txtPath.Enabled = false;
        progress.Value = 5;
        lblStatus.Text = "Stopping any running instance...";

        bool makeDesktop = chkDesktop.Checked;
        bool makeStart = chkStartMenu.Checked;
        bool makeStartup = chkStartup.Checked;
        bool launchNow = chkLaunch.Checked;

        Thread worker = new Thread(() =>
        {
            try
            {
                foreach (var p in Process.GetProcessesByName("DesktopCatSanctuary"))
                {
                    try { p.Kill(); p.WaitForExit(2000); } catch { }
                }

                UpdateProgress(15, "Extracting standalone cat engine & sprites...");
                if (Directory.Exists(targetDir))
                {
                    try { Directory.Delete(targetDir, true); } catch { }
                }
                Directory.CreateDirectory(targetDir);

                using (Stream zipStream = Assembly.GetExecutingAssembly().GetManifestResourceStream("PayloadZip"))
                using (ZipArchive archive = new ZipArchive(zipStream, ZipArchiveMode.Read))
                {
                    int total = Math.Max(1, archive.Entries.Count);
                    int count = 0;
                    foreach (ZipArchiveEntry entry in archive.Entries)
                    {
                        string destPath = Path.GetFullPath(Path.Combine(targetDir, entry.FullName));
                        if (!destPath.StartsWith(Path.GetFullPath(targetDir), StringComparison.OrdinalIgnoreCase))
                            continue;

                        if (string.IsNullOrEmpty(entry.Name))
                        {
                            Directory.CreateDirectory(destPath);
                        }
                        else
                        {
                            Directory.CreateDirectory(Path.GetDirectoryName(destPath));
                            entry.ExtractToFile(destPath, true);
                        }
                        count++;
                        if (count % 15 == 0)
                        {
                            int pct = 15 + (int)(65.0 * count / total);
                            UpdateProgress(Math.Min(80, pct), "Extracting files (" + count + "/" + total + ")...");
                        }
                    }
                }

                string exePath = Path.Combine(targetDir, "DesktopCatSanctuary.exe");
                string uninstPath = Path.Combine(targetDir, "Uninstall.exe");

                UpdateProgress(85, "Creating shortcuts...");
                if (makeDesktop)
                {
                    string deskLnk = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Desktop Cat Sanctuary.lnk");
                    CreateShortcut(deskLnk, exePath, targetDir, "Interactive Windows Desktop Cat Pets");
                }

                if (makeStart)
                {
                    string startFolder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Desktop Cat Sanctuary");
                    Directory.CreateDirectory(startFolder);
                    CreateShortcut(Path.Combine(startFolder, "Desktop Cat Sanctuary.lnk"), exePath, targetDir, "Interactive Windows Desktop Cat Pets");
                    if (File.Exists(uninstPath))
                    {
                        CreateShortcut(Path.Combine(startFolder, "Uninstall Desktop Cat Sanctuary.lnk"), uninstPath, targetDir, "Uninstall Desktop Cat Sanctuary");
                    }
                }

                UpdateProgress(92, "Registering application...");
                RegisterApp(targetDir, exePath, uninstPath, makeStartup);

                UpdateProgress(100, "Installation complete!");

                if (launchNow && File.Exists(exePath))
                {
                    ProcessStartInfo psi = new ProcessStartInfo(exePath);
                    psi.WorkingDirectory = targetDir;
                    Process.Start(psi);
                }

                this.Invoke((MethodInvoker)delegate
                {
                    MessageBox.Show(this, "Desktop Cat Sanctuary has been installed!", "Setup Complete", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    this.Close();
                });
            }
            catch (Exception ex)
            {
                this.Invoke((MethodInvoker)delegate
                {
                    MessageBox.Show(this, "Installation error:\n" + ex.Message, "Setup Error", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    btnInstall.Enabled = true;
                    btnBrowse.Enabled = true;
                    txtPath.Enabled = true;
                });
            }
        });
        worker.IsBackground = true;
        worker.Start();
    }

    private void UpdateProgress(int val, string status)
    {
        if (this.IsHandleCreated)
        {
            this.BeginInvoke((MethodInvoker)delegate
            {
                progress.Value = Math.Max(0, Math.Min(100, val));
                lblStatus.Text = status;
            });
        }
    }

    private static void CreateShortcut(string lnkPath, string targetExe, string workDir, string desc)
    {
        Type shellType = Type.GetTypeFromProgID("WScript.Shell");
        object shell = Activator.CreateInstance(shellType);
        object shortcut = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
        Type scType = shortcut.GetType();
        scType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { targetExe });
        scType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { workDir });
        scType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, shortcut, new object[] { targetExe + ",0" });
        scType.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut, new object[] { desc });
        scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
    }

    private static void RegisterApp(string installDir, string exePath, string uninstPath, bool runAtStartup)
    {
        try
        {
            using (RegistryKey runKey = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run", true))
            {
                if (runKey != null)
                {
                    if (runAtStartup)
                        runKey.SetValue("DesktopCatSanctuary", "\"" + exePath + "\" --minimized");
                    else
                        runKey.DeleteValue("DesktopCatSanctuary", false);
                }
            }

            using (RegistryKey uk = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\DesktopCatSanctuary"))
            {
                if (uk != null)
                {
                    uk.SetValue("DisplayName", "Desktop Cat Sanctuary");
                    uk.SetValue("DisplayIcon", exePath);
                    uk.SetValue("InstallLocation", installDir);
                    uk.SetValue("Publisher", "Desktop Cat Sanctuary");
                    uk.SetValue("DisplayVersion", "1.0.0");
                    uk.SetValue("UninstallString", "\"" + uninstPath + "\"");
                    uk.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    uk.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                }
            }
        }
        catch { }
    }
}
