#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use eframe::egui::{self, Color32, RichText, Rounding, Stroke, Vec2};

const PRIMARY_DNS: &str = "77.238.120.117";
const SECONDARY_DNS: &str = "77.238.120.116";

fn main() -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([440.0, 420.0])
            .with_min_inner_size([380.0, 360.0])
            .with_title("DNS Setter"),
        ..Default::default()
    };

    eframe::run_native(
        "DNS Setter",
        options,
        Box::new(|cc| Ok(Box::new(DnsApp::new(cc)))),
    )?;
    Ok(())
}

fn run_ps(command: &str) -> (bool, String) {
    let output = match std::process::Command::new("powershell")
        .args([
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            command,
        ])
        .output()
    {
        Ok(o) => o,
        Err(e) => return (false, format!("Failed to start PowerShell: {e}")),
    };

    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_string();
    let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
    let ok = output.status.success();
    let combined = match (stdout.is_empty(), stderr.is_empty()) {
        (true, true) => "(no output)".to_string(),
        (false, true) => stdout,
        (true, false) => stderr,
        (false, false) => format!("{stdout}\n{stderr}"),
    };
    (ok, combined)
}

fn ps_single_quoted(s: &str) -> String {
    format!("'{}'", s.replace('\'', "''"))
}

fn list_up_adapters() -> Vec<String> {
    let cmd = "Get-NetAdapter | Where-Object { $_.Status -eq 'Up' } | ForEach-Object { $_.Name }";
    let (ok, text) = run_ps(cmd);
    if !ok {
        return Vec::new();
    }
    text.lines()
        .map(str::trim)
        .filter(|l| !l.is_empty())
        .map(String::from)
        .collect()
}

fn set_dns_on_adapter(adapter: &str) -> (bool, String) {
    let alias = ps_single_quoted(adapter);
    let cmd = format!(
        "Set-DnsClientServerAddress -InterfaceAlias {alias} -ServerAddresses('{PRIMARY_DNS}','{SECONDARY_DNS}')"
    );
    run_ps(&cmd)
}

fn flush_dns() -> (bool, String) {
    let output = std::process::Command::new("ipconfig")
        .args(["/flushdns"])
        .output();

    match output {
        Ok(o) => {
            let ok = o.status.success();
            let msg = String::from_utf8_lossy(&o.stdout)
                .trim()
                .to_string();
            let err = String::from_utf8_lossy(&o.stderr).trim().to_string();
            let combined = if err.is_empty() { msg } else { format!("{msg}\n{err}") };
            (ok, if combined.is_empty() { "(no output)".into() } else { combined })
        }
        Err(e) => (false, format!("Failed to run ipconfig: {e}")),
    }
}

struct DnsApp {
    adapters: Vec<String>,
    selected: Option<usize>,
    status: String,
    status_ok: bool,
}

impl DnsApp {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        apply_dark_theme(&cc.egui_ctx);
        let adapters = list_up_adapters();
        let selected = if adapters.is_empty() { None } else { Some(0) };
        Self {
            adapters,
            selected,
            status: String::new(),
            status_ok: true,
        }
    }

    fn refresh_adapters(&mut self) {
        self.adapters = list_up_adapters();
        self.selected = if self.adapters.is_empty() {
            None
        } else {
            Some(self.selected.unwrap_or(0).min(self.adapters.len() - 1))
        };
    }

    fn set_status(&mut self, ok: bool, msg: impl Into<String>) {
        self.status_ok = ok;
        self.status = msg.into();
    }
}

fn apply_dark_theme(ctx: &egui::Context) {
    let mut visuals = egui::Visuals::dark();
    visuals.override_text_color = Some(Color32::from_rgb(230, 230, 232));
    visuals.panel_fill = Color32::from_rgb(38, 38, 40);
    visuals.window_fill = Color32::from_rgb(28, 28, 30);
    visuals.extreme_bg_color = Color32::from_rgb(22, 22, 24);
    visuals.faint_bg_color = Color32::from_rgb(48, 48, 52);
    visuals.widgets.noninteractive.bg_fill = Color32::from_rgb(50, 50, 54);
    visuals.widgets.inactive.bg_fill = Color32::from_rgb(58, 58, 62);
    visuals.widgets.hovered.bg_fill = Color32::from_rgb(72, 72, 78);
    visuals.widgets.active.bg_fill = Color32::from_rgb(82, 82, 90);
    visuals.widgets.inactive.weak_bg_fill = Color32::from_rgb(52, 52, 56);
    visuals.widgets.hovered.weak_bg_fill = Color32::from_rgb(68, 68, 74);
    visuals.widgets.open.bg_fill = Color32::from_rgb(62, 62, 68);
    visuals.selection.bg_fill = Color32::from_rgb(70, 120, 180);
    visuals.window_stroke = Stroke::new(1.0, Color32::from_rgb(60, 60, 64));
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0, Color32::from_rgb(55, 55, 60));
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0, Color32::from_rgb(70, 70, 76));
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0, Color32::from_rgb(90, 90, 98));
    visuals.widgets.active.bg_stroke = Stroke::new(1.0, Color32::from_rgb(100, 100, 110));
    ctx.set_visuals(visuals);

    let mut style = (*ctx.style()).clone();
    style.spacing.item_spacing = Vec2::new(10.0, 12.0);
    style.spacing.button_padding = Vec2::new(18.0, 10.0);
    style.spacing.window_margin = egui::Margin::same(16.0);
    let r = Rounding::same(10.0);
    style.visuals.widgets.noninteractive.rounding = r;
    style.visuals.widgets.inactive.rounding = r;
    style.visuals.widgets.hovered.rounding = r;
    style.visuals.widgets.active.rounding = r;
    style.visuals.widgets.open.rounding = r;
    ctx.set_style(style);
}

impl eframe::App for DnsApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        egui::CentralPanel::default().show(ctx, |ui| {
            ui.vertical_centered(|ui| {
                ui.add_space(8.0);
                ui.label(
                    RichText::new("DNS Setter")
                        .strong()
                        .size(22.0)
                        .color(Color32::from_rgb(240, 240, 242)),
                );
                ui.add_space(4.0);
                ui.label(
                    RichText::new("Windows — set custom DNS or flush the resolver cache")
                        .size(13.0)
                        .color(Color32::from_rgb(160, 160, 168)),
                );
                ui.add_space(20.0);
            });

            ui.separator();

            ui.add_space(12.0);
            ui.label(
                RichText::new("Target DNS servers")
                    .strong()
                    .color(Color32::from_rgb(200, 200, 206)),
            );
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                dns_chip(ui, PRIMARY_DNS, true);
                ui.add_space(8.0);
                dns_chip(ui, SECONDARY_DNS, false);
            });

            ui.add_space(18.0);
            ui.label(
                RichText::new("Network adapter")
                    .strong()
                    .color(Color32::from_rgb(200, 200, 206)),
            );
            ui.add_space(6.0);

            ui.horizontal(|ui| {
                let refresh_w = 88.0;
                let combo_w = (ui.available_width() - refresh_w - 8.0).max(160.0);
                let selected_text = self
                    .selected
                    .and_then(|i| self.adapters.get(i).map(|s| s.as_str()))
                    .unwrap_or("Select adapter…");
                egui::ComboBox::from_id_salt("adapter_combo")
                    .width(combo_w)
                    .selected_text(selected_text)
                    .show_ui(ui, |ui| {
                        for (i, name) in self.adapters.iter().enumerate() {
                            let is_sel = self.selected == Some(i);
                            if ui.selectable_label(is_sel, name).clicked() {
                                self.selected = Some(i);
                            }
                        }
                    });
                if ui
                    .add_sized([refresh_w, ui.spacing().interact_size.y], egui::Button::new("Refresh"))
                    .clicked()
                {
                    self.refresh_adapters();
                }
            });

            if self.adapters.is_empty() {
                ui.add_space(6.0);
                ui.label(
                    RichText::new("No “Up” adapters found. Connect a network interface and tap Refresh.")
                        .italics()
                        .color(Color32::from_rgb(180, 140, 100)),
                );
            }

            ui.add_space(22.0);

            let can_apply = self.selected.is_some() && !self.adapters.is_empty();
            let apply = ui.add_enabled(
                can_apply,
                egui::Button::new(RichText::new("Apply DNS").size(15.0).strong())
                    .min_size(Vec2::new(ui.available_width(), 44.0)),
            );
            if apply.clicked() {
                if let Some(i) = self.selected {
                    if let Some(name) = self.adapters.get(i).cloned() {
                        let (ok, msg) = set_dns_on_adapter(&name);
                        self.set_status(
                            ok,
                            if ok {
                                format!("DNS set on “{name}”.")
                            } else {
                                format!("Could not set DNS on “{name}”.\n{msg}\n\nTip: run this app as Administrator.")
                            },
                        );
                    }
                }
            }

            ui.add_space(10.0);

            let flush = ui
                .add(
                    egui::Button::new(RichText::new("Flush DNS cache").size(14.0))
                        .min_size(Vec2::new(ui.available_width(), 40.0)),
                )
                .on_hover_text("Runs: ipconfig /flushdns");
            if flush.clicked() {
                let (ok, msg) = flush_dns();
                self.set_status(
                    ok,
                    if ok {
                        format!("DNS cache flushed.\n{msg}")
                    } else {
                        format!("Flush may have failed.\n{msg}")
                    },
                );
            }

            if !self.status.is_empty() {
                ui.add_space(16.0);
                let color = if self.status_ok {
                    Color32::from_rgb(140, 200, 150)
                } else {
                    Color32::from_rgb(240, 140, 130)
                };
                egui::Frame::none()
                    .fill(Color32::from_rgb(34, 34, 38))
                    .stroke(Stroke::new(1.0, Color32::from_rgb(60, 60, 66)))
                    .rounding(Rounding::same(8.0))
                    .inner_margin(egui::Margin::same(12.0))
                    .show(ui, |ui| {
                        ui.label(RichText::new(&self.status).color(color).size(13.0));
                    });
            }

            ui.add_space(12.0);
            ui.label(
                RichText::new("Changing DNS usually requires Administrator rights.")
                    .size(11.0)
                    .color(Color32::from_rgb(120, 120, 128)),
            );
        });
    }
}

fn dns_chip(ui: &mut egui::Ui, text: &str, primary: bool) {
    let (bg, fg) = if primary {
        (
            Color32::from_rgb(55, 95, 135),
            Color32::from_rgb(230, 240, 250),
        )
    } else {
        (
            Color32::from_rgb(52, 58, 68),
            Color32::from_rgb(220, 225, 232),
        )
    };
    egui::Frame::none()
        .fill(bg)
        .stroke(Stroke::new(1.0, Color32::from_rgb(75, 80, 90)))
        .rounding(Rounding::same(8.0))
        .inner_margin(egui::Margin::symmetric(14.0, 8.0))
        .show(ui, |ui| {
            ui.label(
                RichText::new(text)
                    .monospace()
                    .strong()
                    .color(fg)
                    .size(14.0),
            );
        });
}
