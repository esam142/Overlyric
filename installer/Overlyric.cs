// Overlyric one-click exe. The whole app rides inside it as a zip resource ("app.zip"). The first run, or a new
// version, unpacks it to %LOCALAPPDATA%\Programs\Overlyric and adds desktop and Start menu shortcuts and an
// Apps & features entry; every run then starts Overlyric. build_share.py compiles it with Windows' own C# compiler.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

static class Launcher
{
    const string Name = "Overlyric";
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Overlyric";

    [STAThread]
    static int Main(string[] args)
    {
        string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", Name);
        bool test = args.Length == 2 && args[0] == "--dir"; // tests unpack elsewhere and leave shortcuts and registry alone
        if (test) dir = Path.GetFullPath(args[1]);
        string exe = Path.Combine(dir, Name + ".exe");
        string stamp = Path.Combine(dir, "version.txt");
        if (!File.Exists(exe) || !File.Exists(stamp) || File.ReadAllText(stamp) != Build.Id)
        {
            if (!Unpack(dir)) return 1;
            File.WriteAllText(stamp, Build.Id);
            if (!test) Register(dir, exe);
        }
        Process.Start(new ProcessStartInfo(exe) { WorkingDirectory = dir });
        return 0;
    }

    // A small window with a progress bar while the app unpacks.
    static bool Unpack(string dir)
    {
        Application.EnableVisualStyles();
        var form = new Form { Text = Name, Width = 440, Height = 140, FormBorderStyle = FormBorderStyle.FixedDialog,
                              MaximizeBox = false, MinimizeBox = false, StartPosition = FormStartPosition.CenterScreen };
        form.Controls.Add(new Label { Text = "Setting up Overlyric, one time only...", Left = 18, Top = 18, Width = 390 });
        var bar = new ProgressBar { Left = 18, Top = 48, Width = 388, Height = 22 };
        form.Controls.Add(bar);
        int progress = 0;
        bool finished = false;
        Exception error = null;
        var worker = new Thread(() =>
        {
            try { Extract(dir, p => progress = p); }
            catch (Exception ex) { error = ex; }
            finished = true;
        }) { IsBackground = true };
        var timer = new System.Windows.Forms.Timer { Interval = 100 };
        timer.Tick += (s, e) => { bar.Value = progress; if (finished) form.Close(); };
        form.Shown += (s, e) => { worker.Start(); timer.Start(); };
        Application.Run(form);
        if (!finished) return false; // closed by hand: the next run starts over
        if (error != null)
        {
            MessageBox.Show("Overlyric could not be set up:\n\n" + error.Message, Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return false;
        }
        return true;
    }

    static void Extract(string dir, Action<int> report)
    {
        Stop(dir);
        if (File.Exists(Path.Combine(dir, Name + ".exe"))) Directory.Delete(dir, true); // only ever our own earlier copy
        Directory.CreateDirectory(dir);
        string root = dir + Path.DirectorySeparatorChar;
        using (var zip = new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip")))
        {
            int done = 0, total = zip.Entries.Count;
            foreach (var entry in zip.Entries)
            {
                // The zip holds one top folder (Overlyric/): its contents go straight into dir.
                string rel = entry.FullName.Substring(entry.FullName.IndexOf('/') + 1);
                string target = Path.GetFullPath(Path.Combine(dir, rel));
                if (target.StartsWith(root, StringComparison.OrdinalIgnoreCase)) // nothing may land outside dir
                {
                    if (entry.FullName.EndsWith("/")) Directory.CreateDirectory(target);
                    else
                    {
                        Directory.CreateDirectory(Path.GetDirectoryName(target));
                        entry.ExtractToFile(target, true);
                    }
                }
                report(++done * 100 / total);
            }
        }
    }

    // An older copy may still be running (the overlay and its Python): close it before replacing its files.
    static void Stop(string dir)
    {
        string root = dir + Path.DirectorySeparatorChar;
        foreach (var p in Process.GetProcesses())
        {
            try
            {
                if (p.MainModule.FileName.StartsWith(root, StringComparison.OrdinalIgnoreCase)) { p.Kill(); p.WaitForExit(5000); }
            }
            catch { } // system and other users' processes can't be read: they aren't ours
        }
    }

    static void Register(string dir, string exe)
    {
        string icon = Path.Combine(dir, "icon.ico");
        string desktop = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), Name + ".lnk");
        string menu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), Name + ".lnk");
        Shortcut(desktop, exe, dir, icon);
        Shortcut(menu, exe, dir, icon);
        string uninstall = Path.Combine(dir, "uninstall.cmd");
        File.WriteAllText(uninstall, string.Join("\r\n", new[] {
            "@echo off",
            "taskkill /f /t /im " + Name + ".exe >nul 2>&1",
            "timeout /t 2 /nobreak >nul",
            "del \"" + desktop + "\" \"" + menu + "\" >nul 2>&1",
            "reg delete \"HKCU\\" + UninstallKey + "\" /f >nul 2>&1",
            // One line, so cmd never reads this file again after the folder is gone. Settings stay in %LOCALAPPDATA%\overlyric.
            "cd /d \"%TEMP%\" & rd /s /q \"" + dir + "\" & exit /b 0",
            "" }));
        using (var key = Registry.CurrentUser.CreateSubKey(UninstallKey))
        {
            key.SetValue("DisplayName", Name);
            key.SetValue("DisplayIcon", icon);
            key.SetValue("DisplayVersion", Build.Version);
            key.SetValue("Publisher", Name);
            key.SetValue("InstallLocation", dir);
            key.SetValue("UninstallString", "\"" + uninstall + "\"");
            key.SetValue("NoModify", 1);
            key.SetValue("NoRepair", 1);
        }
    }

    static void Shortcut(string lnk, string target, string dir, string icon)
    {
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic s = shell.CreateShortcut(lnk);
        s.TargetPath = target;
        s.WorkingDirectory = dir;
        s.IconLocation = icon;
        s.Description = "Song lyrics over your desktop or any game";
        s.Save();
    }
}
