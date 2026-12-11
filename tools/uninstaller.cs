using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using Microsoft.Win32;

static class UninstallerProgram
{
    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        DialogResult res = MessageBox.Show(
            "Uninstall Desktop Cat Sanctuary from your computer?\n\n(Your saved cat names in AppData will be preserved.)",
            "Uninstall Desktop Cat Sanctuary",
            MessageBoxButtons.YesNo,
            MessageBoxIcon.Question
        );
        if (res != DialogResult.Yes) return;

        try
        {
            foreach (var p in Process.GetProcessesByName("DesktopCatSanctuary"))
            {
                try { p.Kill(); p.WaitForExit(2000); } catch { }
            }
        }
        catch { }

        // Remove Desktop & Start Menu shortcuts
        try
        {
            string desktopLnk = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Desktop Cat Sanctuary.lnk");
            if (File.Exists(desktopLnk)) File.Delete(desktopLnk);

            string startMenuDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Desktop Cat Sanctuary");
            if (Directory.Exists(startMenuDir)) Directory.Delete(startMenuDir, true);
        }
        catch { }

        // Remove Startup & Uninstall registry keys
        try
        {
            using (RegistryKey runKey = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run", true))
            {
                if (runKey != null) runKey.DeleteValue("DesktopCatSanctuary", false);
            }
            Registry.CurrentUser.DeleteSubKeyTree(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\DesktopCatSanctuary", false);
        }
        catch { }

        string appDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
        MessageBox.Show("Desktop Cat Sanctuary has been uninstalled.", "Uninstall Complete", MessageBoxButtons.OK, MessageBoxIcon.Information);

        // Self-delete installation directory after process exits
        try
        {
            ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/C ping 127.0.0.1 -n 2 > nul & rmdir /S /Q \"" + appDir + "\"");
            psi.WindowStyle = ProcessWindowStyle.Hidden;
            psi.CreateNoWindow = true;
            Process.Start(psi);
        }
        catch { }
    }
}
