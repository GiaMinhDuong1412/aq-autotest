// Edusoft giả để thử chạy ẩn trên CI: đăng nhập, tab, cây chức năng, màn hình có lưới + dòng lọc, hộp thông báo, phím tắt.
// Mọi việc nhận được ghi vào nhat-ky.txt cạnh file .exe – bài thử so với nhật ký này.
using System; using System.Drawing; using System.IO; using System.Text; using System.Windows.Forms;
class Luoi : DataGridView {   // như lưới DevExpress: End trong ô lọc là về cuối chữ (không nhảy sang cột cuối), Enter là lọc ngay (kể cả khi lưới hết dòng)
  protected override bool ProcessDataGridViewKey(KeyEventArgs e) { return e.KeyCode != Keys.End && base.ProcessDataGridViewKey(e); }
  protected override bool ProcessDialogKey(Keys k) { if ((k & Keys.KeyCode) == Keys.Enter) { EndEdit(); OnCellEndEdit(new DataGridViewCellEventArgs(CurrentCell.ColumnIndex, CurrentCell.RowIndex)); return true; } return (k & Keys.KeyCode) != Keys.End && base.ProcessDialogKey(k); }
}
static class P {
  public static void Ghi(string s) { File.AppendAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "nhat-ky.txt"), s + "\n", new UTF8Encoding(false)); }
  [STAThread] static void Main() { Application.EnableVisualStyles(); Application.Run(new DangNhap()); }
}
class DangNhap : Form {
  TextBox u = new TextBox { Left = 130, Top = 20, Width = 180 }, p = new TextBox { Left = 130, Top = 55, Width = 180, UseSystemPasswordChar = true };
  public DangNhap() {
    Text = "Edusoft.NET - Đăng nhập"; Width = 380; Height = 190; StartPosition = FormStartPosition.CenterScreen;
    var b = new Button { Text = "Đăng nhập", Left = 130, Top = 95, Width = 100 };
    Controls.Add(new Label { Text = "Tên đăng nhập", Left = 15, Top = 23 }); Controls.Add(new Label { Text = "Mật khẩu", Left = 15, Top = 58 });
    Controls.Add(u); Controls.Add(p); Controls.Add(b);
    b.Click += (s, e) => { P.Ghi("dang-nhap " + u.Text + " " + (p.Text == "Mk@Thu 9" ? "dung" : "sai:" + p.Text.Length));
      if (u.Text == "thu-sai" && p.Text != "Mk@Thu 9") { MessageBox.Show(this, "Đăng nhập không thành công", "EduSoft.NET"); return; }
      if (u.Text == "thu-otp") { var f = new Form { Text = "Xác thực OTP", Width = 380, Height = 200, StartPosition = FormStartPosition.CenterParent };
        var o = new TextBox { Left = 20, Top = 75, Width = 200, BackColor = Color.Magenta, MaxLength = 6 }; var x = new Button { Text = "Xác nhận", Left = 20, Top = 115 };
        x.Click += (y, z) => { P.Ghi("otp " + o.Text); if (o.Text.Length == 6) f.DialogResult = DialogResult.OK; };
        f.AcceptButton = x; f.Controls.Add(new Label { Text = "Vui lòng nhập mã 6 số từ ứng dụng Authenticator của bạn:", Left = 20, Top = 20, Width = 330 }); f.Controls.Add(o); f.Controls.Add(x);
        if (f.ShowDialog(this) != DialogResult.OK) return; }
      Hide(); var c = new Chinh(); c.FormClosed += (x, y) => Close(); c.Show(); };
  }
}
class Chinh : Form {
  TabControl mdi = new TabControl { Dock = DockStyle.Fill };
  public Chinh() {
    Text = "EduSoft.NET [v2026.12K.1]"; Width = 1000; Height = 640; KeyPreview = true; StartPosition = FormStartPosition.CenterScreen;
    var rb = new TabControl { Dock = DockStyle.Top, Height = 60 };
    rb.TabPages.Add("Hệ thống"); rb.TabPages.Add("Sinh viên");
    var t = new TreeView { Dock = DockStyle.Left, Width = 230, Name = "treeChucNang" };
    t.NodeMouseDoubleClick += (s, e) => { if (e.Node.Nodes.Count == 0) Mo(e.Node.Text); };
    rb.SelectedIndexChanged += (s, e) => { t.Nodes.Clear(); if (rb.SelectedIndex == 1) { P.Ghi("tab Sinh viên"); t.Nodes.Add("Hồ sơ").Nodes.Add("Sinh viên học kỳ");
      var r = t.Nodes.Add("Kiểm tra menu"); foreach (var x in new[] { "Danh sách khoa", "Báo lỗi hệ thống", "Hỏi học kỳ", "Tự đóng chương trình", "Danh sách ngành" }) r.Nodes.Add(x); } };
    Controls.Add(mdi); Controls.Add(t); Controls.Add(rb);
  }
  protected override bool ProcessCmdKey(ref Message m, Keys k) {
    if (k == (Keys.Control | Keys.Shift | Keys.T)) { P.Ghi("phim Ctrl+Shift+T"); return true; }
    if (k == Keys.Escape) P.Ghi("phim Esc");
    return base.ProcessCmdKey(ref m, k);
  }
  void Mo(string ten) {
    P.Ghi("mo " + ten);
    if (ten == "Báo lỗi hệ thống") { var f = new Form { Text = "Lỗi", Width = 420, Height = 180, StartPosition = FormStartPosition.CenterParent };
      f.Controls.Add(new Label { Name = "lblThongBao", Text = "Đã xảy ra lỗi khi xử lý nghiệp vụ: Object reference not set to an instance of an object.", Dock = DockStyle.Top, Height = 60 });
      var ok = new Button { Text = "Đóng", Left = 160, Top = 90 }; ok.Click += (s, e) => f.Close(); f.Controls.Add(ok); f.ShowDialog(this); return; }
    if (ten == "Hỏi học kỳ") { MessageBox.Show(this, "Chưa chọn học kỳ làm việc", "Thông báo"); return; }
    if (ten == "Tự đóng chương trình") { Environment.Exit(3); }
    var tp = new TabPage(ten); mdi.TabPages.Add(tp); mdi.SelectedTab = tp;
    var tren = new Panel { Dock = DockStyle.Top, Height = 40 };
    var g = new Luoi { Dock = DockStyle.Fill, AllowUserToAddRows = false, EditMode = DataGridViewEditMode.EditOnEnter, RowHeadersVisible = false };
    g.Columns.Add("ma", "Mã SV"); g.Columns.Add("ten", "Họ tên"); g.Columns[1].Width = 220;
    Action<string> loc = v => { P.Ghi("loc [" + v + "]"); while (g.Rows.Count > 1) g.Rows.RemoveAt(1);
      foreach (var x in new[] { "SV001|An", "SV002|Bình", "SV003|Chi" }) if (v == "" || x.StartsWith(v)) g.Rows.Add(x.Split('|')); };
    g.Rows.Add("", ""); loc("");
    g.CellEndEdit += (s, e) => { if (e.RowIndex == 0 && e.ColumnIndex == 0) { var v = Convert.ToString(g[0, 0].Value); BeginInvoke(new Action(() => loc(v))); } };
    var xem = new Button { Text = "Xem thông báo", Left = 5, Top = 8, Width = 120 };
    xem.Click += (s, e) => { P.Ghi("bam Xem thông báo"); MessageBox.Show(this, "Đã xem xong 3 dòng", "Thông báo"); P.Ghi("dong thong bao"); };
    var gc = new TextBox { Left = 260, Top = 9, Width = 200, BackColor = Color.Magenta, Name = "txtGhiChu" };
    gc.TextChanged += (s, e) => P.Ghi("ghi chu [" + gc.Text + "]");
    tren.Controls.Add(xem); tren.Controls.Add(gc); tp.Controls.Add(g); tp.Controls.Add(tren);
    var x2 = new Button { Text = "Close", Width = 16, Height = 14, FlatStyle = FlatStyle.Flat };           // nút X nằm trên tab như Edusoft
    Controls.Add(x2); var r = mdi.GetTabRect(mdi.TabPages.IndexOf(tp));
    mdi.ItemSize = new Size(150, 22); mdi.SizeMode = TabSizeMode.Fixed; r = mdi.GetTabRect(mdi.TabPages.IndexOf(tp));
    x2.Location = PointToClient(mdi.PointToScreen(new Point(r.Right - 20, r.Top + 4))); x2.BringToFront();
    x2.Click += (s, e) => { P.Ghi("dong " + ten); mdi.TabPages.Remove(tp); x2.Dispose(); };
  }
}
