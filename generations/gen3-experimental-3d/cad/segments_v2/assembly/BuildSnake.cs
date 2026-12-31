// Builds the full snake in SolidWorks with 12 moving joints, from the STEP files in "parts".
// Run "Build_in_SolidWorks.cmd". Needs a working SolidWorks licence. Nothing outside "solidworks" is changed.
using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swconst;

class BuildSnake
{
    const double MM = 0.001, STOP = 40;            // the stop lines sit 40 mm from each joint
    const double HEAD = 82, MID = 106;
    static ISldWorks sw; static string dir, outDir, asmTemplate; static int problems = 0;

    static void Say(string s) { Console.WriteLine(s); }
    static void Problem(string s) { problems++; Console.WriteLine("  PROBLEM: " + s); }
    static string P(string n) { return Path.Combine(outDir, n); }

    [STAThread]
    static int Main(string[] args)
    {
        dir = Path.GetFullPath(args[0]); outDir = Path.Combine(dir, "solidworks");
        try { return Run(); }
        catch (Exception e) { Say("STOPPED: " + e.Message + "\n" + e.StackTrace); return 1; }
    }

    static int Run()
    {
        Directory.CreateDirectory(outDir);
        if (File.Exists(P("FULL_SNAKE.SLDASM"))) { Say("solidworks\\FULL_SNAKE.SLDASM already exists. Rename or delete the solidworks folder to build it again."); return 1; }
        Say("Starting SolidWorks. This can take a minute.");
        sw = (ISldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application"));
        sw.Visible = true;
        for (int i = 0; i < 180 && !sw.StartupProcessCompleted; i++) Thread.Sleep(1000);
        asmTemplate = FindTemplate();
        int link3d = (int)swUserPreferenceToggle_e.swMultiCAD_Enable3DInterconnect, ask = (int)swUserPreferenceToggle_e.swInputDimValOnCreate;
        bool had3d = sw.GetUserPreferenceToggle(link3d), hadAsk = sw.GetUserPreferenceToggle(ask);
        sw.SetUserPreferenceToggle(link3d, false); sw.SetUserPreferenceToggle(ask, false);
        try { Build(); }
        finally { sw.SetUserPreferenceToggle(link3d, had3d); sw.SetUserPreferenceToggle(ask, hadAsk); }
        Say(problems == 0 ? "\nDONE. Open solidworks\\FULL_SNAKE.SLDASM and drag any segment." : "\nFinished with " + problems + " problem(s). See the lines above.");
        return problems == 0 ? 0 : 2;
    }

    static string FindTemplate()
    {
        string t = sw.GetUserPreferenceStringValue((int)swUserPreferenceStringValue_e.swDefaultTemplateAssembly);
        if (!String.IsNullOrEmpty(t) && File.Exists(t)) return t;
        string data = System.Environment.GetFolderPath(System.Environment.SpecialFolder.CommonApplicationData);
        foreach (string root in new[] { Path.Combine(data, "SOLIDWORKS"), Path.Combine(data, "SolidWorks") })
            if (Directory.Exists(root)) foreach (string f in Directory.GetFiles(root, "*.asmdot", SearchOption.AllDirectories)) return f;
        throw new Exception("No assembly template found. In SolidWorks open Options > Default Templates and choose one, then run this again.");
    }

    // ---------------------------------------------------------------- parts
    static void Import(string name, int colour)
    {
        int err = 0, warn = 0;
        ModelDoc2 d = (ModelDoc2)sw.LoadFile4(Path.Combine(dir, "parts", name + ".step"), "r", null, ref err);
        if (d == null) throw new Exception("Could not import " + name + ".step (error " + err + ")");
        if (d.GetType() == (int)swDocumentTypes_e.swDocPART)
        {
            double[] look = { ((colour >> 16) & 255) / 255.0, ((colour >> 8) & 255) / 255.0, (colour & 255) / 255.0, 1, 1, .4, .4, 0, 0 };
            d.MaterialPropertyValues = look;
        }
        bool ok = d.Extension.SaveAs(P(name + ".SLDPRT"), 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, ref err, ref warn);
        string title = d.GetTitle(); sw.CloseDoc(title);
        if (!ok || !File.Exists(P(name + ".SLDPRT"))) throw new Exception("Could not save " + name + ".SLDPRT (error " + err + ")");
        Say("  part " + name);
    }

    static ModelDoc2 Open(string file, bool assembly)
    {
        int err = 0, warn = 0;
        int type = assembly ? (int)swDocumentTypes_e.swDocASSEMBLY : (int)swDocumentTypes_e.swDocPART;
        ModelDoc2 d = (ModelDoc2)sw.OpenDoc6(P(file), type, (int)swOpenDocOptions_e.swOpenDocOptions_Silent, "", ref err, ref warn);
        if (d == null) throw new Exception("Could not open " + file + " (error " + err + ")");
        return d;
    }

    static void Save(ModelDoc2 d, string file)
    {
        int err = 0, warn = 0;
        d.ForceRebuild3(false);
        if (!d.Extension.SaveAs(P(file), 0, (int)swSaveAsOptions_e.swSaveAsOptions_Silent, null, ref err, ref warn)) throw new Exception("Could not save " + file + " (error " + err + ")");
    }

    // ---------------------------------------------------------------- links
    static string[] StandardPlanes(ModelDoc2 d)       // Front, Top, Right, whatever the language calls them
    {
        List<string> n = new List<string>();
        for (Feature f = (Feature)d.FirstFeature(); f != null && n.Count < 3; f = (Feature)f.GetNextFeature())
            if (f.GetTypeName2() == "RefPlane") n.Add(f.Name);
        return n.ToArray();
    }

    static void Pick(ModelDoc2 d, string name, bool add)
    {
        for (Feature f = (Feature)d.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            if (f.Name == name) { if (!f.Select2(add, 0)) throw new Exception("Could not select " + name); return; }
        throw new Exception("Missing " + name);
    }

    static void PlaneAt(ModelDoc2 d, string right, double x, string name)
    {
        d.ClearSelection2(true); Pick(d, right, false);
        Feature f = (Feature)d.FeatureManager.InsertRefPlane((int)swRefPlaneReferenceConstraints_e.swRefPlaneReferenceConstraint_Distance, x * MM, 0, 0, 0, 0);
        if (f == null) throw new Exception("Could not make plane " + name);
        f.Name = name;
    }

    static void AxisWhere(ModelDoc2 d, string a, string b, string name)
    {
        d.ClearSelection2(true); Pick(d, a, false); Pick(d, b, true);
        if (!d.InsertAxis2(true)) throw new Exception("Could not make axis " + name);
        for (Feature f = (Feature)d.FirstFeature(); f != null; f = (Feature)f.GetNextFeature())
            if (f.GetTypeName2() == "RefAxis" && !f.Name.StartsWith("JOINT_")) { f.Name = name; return; }
        throw new Exception("Could not find axis " + name);
    }

    static string[] Link(string file, string[] parts, bool front, double rear)
    {
        foreach (string p in parts) Open(p + ".SLDPRT", false);
        ModelDoc2 d = (ModelDoc2)sw.NewDocument(asmTemplate, 0, 0, 0);
        if (d == null) throw new Exception("Could not start " + file);
        AssemblyDoc a = (AssemblyDoc)d;
        double[] t = new double[16 * parts.Length]; string[] names = new string[parts.Length], cs = new string[parts.Length];
        for (int i = 0; i < parts.Length; i++) { Identity().CopyTo(t, 16 * i); names[i] = P(parts[i] + ".SLDPRT"); cs[i] = ""; }
        object[] c = (object[])a.AddComponents3(names, t, cs);
        if (c == null || c.Length != parts.Length) throw new Exception("Could not add the parts of " + file);
        d.ClearSelection2(true);
        foreach (object o in c) ((Component2)o).Select4(true, null, false);
        a.FixComponent(); d.ClearSelection2(true);
        string[] s = StandardPlanes(d);
        if (s.Length < 3) throw new Exception("The assembly template has no standard planes");
        if (front)
        {
            AxisWhere(d, s[0], s[2], "JOINT_FRONT");
            PlaneAt(d, s[2], STOP, "P_FRONT_STOP"); AxisWhere(d, "P_FRONT_STOP", s[0], "JOINT_FRONT_STOP");
        }
        if (rear > 0)
        {
            PlaneAt(d, s[2], rear, "P_REAR"); AxisWhere(d, "P_REAR", s[1], "JOINT_REAR");
            PlaneAt(d, s[2], rear - STOP, "P_REAR_STOP"); AxisWhere(d, "P_REAR_STOP", s[1], "JOINT_REAR_STOP");
        }
        Save(d, file); sw.CloseDoc(d.GetTitle());
        foreach (string p in parts) sw.CloseDoc(p + ".SLDPRT");
        Say("  link " + file);
        return s;
    }

    // ---------------------------------------------------------------- positions: rows are the part's x, y, z directions, then the origin
    static double[] Identity() { return new double[] { 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0 }; }

    static double[] Next(double[] m, double length, bool pitch)
    {
        double[] r = new double[16]; r[12] = 1; double s = pitch ? -1 : 1;
        for (int k = 0; k < 3; k++)
        {
            r[k] = m[k]; r[3 + k] = s * m[6 + k]; r[6 + k] = -s * m[3 + k];
            r[9 + k] = m[9 + k] + length * MM * m[k];
        }
        return r;
    }

    static double Off(Component2 c, double[] want)
    {
        double[] got = (double[])c.Transform2.ArrayData; double worst = 0;
        for (int k = 0; k < 9; k++) worst = Math.Max(worst, Math.Abs(got[k] - want[k]) * 100);
        for (int k = 9; k < 12; k++) worst = Math.Max(worst, Math.Abs(got[k] - want[k]) * 1000);
        return worst;
    }

    static Feature Mate(ModelDoc2 d, Component2 a, string fa, Component2 b, string fb, string name, double dist, double hi, double lo)
    {
        d.ClearSelection2(true);
        Feature x = a.FeatureByName(fa), y = b.FeatureByName(fb);
        if (x == null || y == null) { Problem(name + ": missing " + (x == null ? fa : fb)); return null; }
        x.Select2(false, 1); y.Select2(true, 1);
        int type = dist > 0 ? (int)swMateType_e.swMateDISTANCE : (int)swMateType_e.swMateCOINCIDENT, err;
        object m = ((AssemblyDoc)d).AddMate5(type, (int)swMateAlign_e.swMateAlignCLOSEST, false, dist * MM, hi * MM, lo * MM, 1, 1, 0, 0, 0, false, false, 0, out err);
        d.ClearSelection2(true);
        if (m == null || err != (int)swAddMateError_e.swAddMateError_NoError) { if (name != "") Problem(name + " was not made (error " + err + ")"); return null; }
        Feature f = (Feature)m; if (name != "") f.Name = name;
        return f;
    }

    // ---------------------------------------------------------------- everything
    static void Build()
    {
        Say("1/4 Importing parts");
        Import("head", 0xD98C3F); Import("middle", 0x5B7FA6); Import("tail", 0x6A9A62); Import("servo_body", 0x2B2D31);
        Import("horns_head", 0xC4C7CC); Import("horns_mid_to_yaw", 0xC4C7CC); Import("horns_mid_to_pitch", 0xC4C7CC);
        Import("waveshare_servo_driver_esp32", 0x1F6F4A); Import("xiao_esp32s3_sense", 0x1D1F24);
        Import("vl53l5cx_pololu_3417", 0x7A3FA0); Import("vl53l4cd_pololu_3692", 0x7A3FA0);

        Say("2/4 Building links");
        string[] s = Link("LINK_HEAD.SLDASM", new[] { "head", "horns_head", "xiao_esp32s3_sense", "vl53l5cx_pololu_3417", "vl53l4cd_pololu_3692" }, false, HEAD);
        Link("LINK_MID_PITCH.SLDASM", new[] { "middle", "servo_body", "horns_mid_to_yaw" }, true, MID);
        Link("LINK_MID_YAW.SLDASM", new[] { "middle", "servo_body", "horns_mid_to_pitch" }, true, MID);
        Link("LINK_TAIL.SLDASM", new[] { "tail", "servo_body", "waveshare_servo_driver_esp32" }, true, 0);

        Say("3/4 Joining 13 links with 12 joints");
        string[] file = new string[13], cs = new string[13]; double[][] pose = new double[13][]; double[] all = new double[16 * 13];
        for (int i = 0; i < 13; i++)
        {
            pose[i] = i == 0 ? Identity() : Next(pose[i - 1], i == 1 ? HEAD : MID, i % 2 == 1);
            file[i] = P(i == 0 ? "LINK_HEAD.SLDASM" : i == 12 ? "LINK_TAIL.SLDASM" : i % 2 == 1 ? "LINK_MID_PITCH.SLDASM" : "LINK_MID_YAW.SLDASM");
            cs[i] = ""; pose[i].CopyTo(all, 16 * i);
        }
        foreach (string f in new[] { "LINK_HEAD.SLDASM", "LINK_MID_PITCH.SLDASM", "LINK_MID_YAW.SLDASM", "LINK_TAIL.SLDASM" }) Open(f, true);
        ModelDoc2 d = (ModelDoc2)sw.NewDocument(asmTemplate, 0, 0, 0); AssemblyDoc a = (AssemblyDoc)d;
        object[] raw = (object[])a.AddComponents3(file, all, cs);
        if (raw == null || raw.Length != 13) throw new Exception("Could not add the 13 links");
        Component2[] c = new Component2[13]; for (int i = 0; i < 13; i++) c[i] = (Component2)raw[i];
        d.ClearSelection2(true); for (int i = 1; i < 13; i++) c[i].Select4(true, null, false); a.UnfixComponent();
        d.ClearSelection2(true); c[0].Select4(false, null, false); a.FixComponent(); d.ClearSelection2(true);
        for (int i = 1; i < 13; i++)
        {
            string n = "ID" + i.ToString("00") + (i % 2 == 1 ? "_PITCH" : "_YAW");
            Mate(d, c[i - 1], "JOINT_REAR", c[i], "JOINT_FRONT", n + "_axis", 0, 0, 0);
            Mate(d, c[i - 1], s[0], c[i], s[1], n + "_centre", 0, 0, 0);
            // Straight: stop lines 80 mm apart. At 120 degrees either way: 40 mm. So one distance limit stops both directions.
            Mate(d, c[i - 1], "JOINT_REAR_STOP", c[i], "JOINT_FRONT_STOP", n + "_stop_120", 2 * STOP, 2 * STOP + .5, STOP);
        }
        d.ForceRebuild3(false);
        for (int i = 0; i < 13; i++) { double off = Off(c[i], pose[i]); if (off > .1) Problem("link " + i + " moved while joining (" + off.ToString("0.00") + ")"); }
        d.ShowNamedView2("*Isometric", -1); d.ViewZoomtofit2();
        Save(d, "FULL_SNAKE.SLDASM"); Say("  saved solidworks\\FULL_SNAKE.SLDASM");

        Say("4/4 Trying two joints (the saved file is not changed)");
        foreach (int i in new[] { 1, 2 })
        {
            Feature ok = Mate(d, c[i - 1], "JOINT_REAR_STOP", c[i], "JOINT_FRONT_STOP", "", 2 * STOP * Math.Cos(50 * Math.PI / 180), 0, 0);
            d.ForceRebuild3(false);
            double[] p = (double[])c[i - 1].Transform2.ArrayData, q = (double[])c[i].Transform2.ArrayData;
            double angle = Math.Acos(Math.Max(-1, Math.Min(1, p[0] * q[0] + p[1] * q[1] + p[2] * q[2]))) * 180 / Math.PI;
            if (ok == null || Math.Abs(angle - 100) > 1) Problem("joint " + i + " should turn to 100 degrees but reads " + angle.ToString("0.0"));
            else Say("  joint " + i + " turns: " + angle.ToString("0.0") + " degrees");
            if (ok != null) { ok.Select2(false, 0); d.Extension.DeleteSelection2(0); }
        }
        sw.CloseDoc(d.GetTitle());
        foreach (string f in new[] { "LINK_HEAD.SLDASM", "LINK_MID_PITCH.SLDASM", "LINK_MID_YAW.SLDASM", "LINK_TAIL.SLDASM" }) sw.CloseDoc(f);
        Open("FULL_SNAKE.SLDASM", true);
    }
}
