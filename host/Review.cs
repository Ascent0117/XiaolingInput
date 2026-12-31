using System;
using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace VoiceBridge {
public partial class SettingsWindow {
 static string CaptureDirectory;
 void Screenshot(string name){root.UpdateLayout();Matrix dpi=PresentationSource.FromVisual(this).CompositionTarget.TransformToDevice;RenderTargetBitmap image=new RenderTargetBitmap((int)Math.Ceiling(root.ActualWidth*dpi.M11),(int)Math.Ceiling(root.ActualHeight*dpi.M22),96*dpi.M11,96*dpi.M22,PixelFormats.Pbgra32);image.Render(root);PngBitmapEncoder encoder=new PngBitmapEncoder();encoder.Frames.Add(BitmapFrame.Create(image));using(FileStream file=File.Create(Path.Combine(CaptureDirectory,name)))encoder.Save(file);}
 async Task CaptureAll(){
  pollTimer.Stop();var checks=new List<string>();
  Design.ForceMotion=true;
  IntPtr hwnd=new System.Windows.Interop.WindowInteropHelper(this).Handle;
  if(Title!=""||(GetWindowLong(hwnd,-16)&0xCF0000)!=0xCF0000||(GetWindowLong(hwnd,-20)&1)==0)throw new Exception("Native caption styles missing");
  checks.Add("Native caption, empty title and icon suppression enabled");
  settings["locale"]="zh";settings["theme_mode"]="light";ApplyTheme();Build();await Task.Delay(250);Screenshot("settings-preview.png");checks.Add("Native home renders without a browser");
  var preview=(TiltCard)pages.Children[2];
  preview.Tilt(.99,.05);await Task.Delay(120);Screenshot("hover-right.png");
  preview.Tilt(.01,.95);await Task.Delay(120);Screenshot("hover-left.png");
  page="themes";Build();await Task.Delay(145);
  if(preview.HasGlow)throw new Exception("Unloaded card retained glow");
  Screenshot("slide.png");await Task.Delay(280);Screenshot("theme-light.png");
  var first=themes["light"];
  var next=themes["dark"];
  first.Tilt(.1,.2);
  next.Tilt(.9,.8);
  await Task.Delay(240);
  if(first.HasGlow||!next.HasGlow)throw new Exception("Glow did not follow pointer");
  next.Return();
  next.Tilt(.2,.4);
  await Task.Delay(200);
  if(!next.HasGlow)throw new Exception("Interrupted fade hid new glow");
  next.Invoke();
  if(first.HasGlow||next.HasGlow)throw new Exception("Theme change retained glow");
  checks.Add("Glow cleared on card change, page unload and theme activation, including interrupted fades");
  for(int frame=1;frame<=7;frame++){await Task.Delay(80);Screenshot("theme-frame-"+frame+".png");if(frame==1)Screenshot("theme-transition.png");}await Task.Delay(100);if(S("theme_mode")!="dark")throw new Exception("Theme card did not activate");Screenshot("theme-dark.png");checks.Add("Card activation changes appearance with radial reveal");
  next.Tilt(.3,.6);
  next.CheckScreenPoint(first.PointToScreen(new Point(12,12)));
  await Task.Delay(460);
  if(next.HasGlow)throw new Exception("Stale glow without MouseLeave");
  Screenshot("after-exit.png");
  checks.Add("Screen position clears hover after switching theme without a MouseLeave event");
  foreach(string palette in new string[]{"blue","dusk","graphite","mint"}){palettes[palette].Invoke();await Task.Delay(600);if(S("palette")!=palette)throw new Exception("Palette failed");}checks.Add("All four color presets activate");
  page="preferences";Build();await Task.Delay(100);if(demo){toggles[0].Toggle();await Task.Delay(400);if(!Flag("autostart")||!toggles[0].Value)throw new Exception("Jelly toggle failed");toggles[0].Toggle();await Task.Delay(400);checks.Add("Jelly toggle roundtrip updates settings; demo does not modify Windows startup");}Screenshot("preferences-preview.png");
  if(demo){
   var testUpdate=new Dictionary<string,object>{{"phase","download"},{"percent",42}};
   snapshot["update"]=testUpdate; Status();await Task.Delay(350);
   if(updateButton.IsEnabled||updateLabel.Text!="下载中  42%"||Math.Abs(updateFill.ActualWidth-PillWidth*.42)>1)throw new Exception("Update progress failed");
   Screenshot("update-progress.png");
   testUpdate["phase"]="ready";testUpdate["percent"]=100;Status();
   if(!updateButton.IsEnabled||updateLabel.Text!="安装更新")throw new Exception("Install action missing");
   testUpdate["phase"]="error";Status();
   if(!updateButton.IsEnabled||!updateLabel.Text.Contains("重试"))throw new Exception("Update retry missing");
   snapshot.Remove("update");
   checks.Add("Update pill shows progress, install and retry");
  }
  settings["locale"]="en";Width=760;Height=680;Build();await Task.Delay(250);Screenshot("english-preview.png");checks.Add("English layout renders at minimum supported width");
  if(demo){
   string[] targets={"en","zh","ja","ko","fr","de","es","pt","ru","ar","hi","it"};
   if(translation.Items.Count!=targets.Length)throw new Exception("Missing translation options");
   for(int i=0;i<targets.Length;i++){
    translation.SelectedIndex=i;
    if(S("translation_target")!=targets[i])throw new Exception("Translation target was not saved");
   }
   translation.SelectedIndex=0;
   checks.Add("All 12 translation targets selectable and saved");
  }
  page="speech";Build();await Task.Delay(380);Screenshot("speech-preview.png");
  if(demo){
   settings["locale"]="zh";settings["theme_mode"]="light";settings["local_model"]="base";
   Width=Design.WindowWidth;Height=Design.WindowHeight;ApplyTheme();Build();
   settings["local_model"]="qwen3-asr";Build();await Task.Delay(400);Screenshot("qwen.png");
   if(progressLabel.Text!="加载模型")throw new Exception("Bundled model reported missing");
   await selectEngine(true);await Task.Delay(280);
   if(S("engine")!="cloud"||apiKey==null)throw new Exception("Switch to cloud failed");
   apiKey.Password="fake-local-ui-test";
   await Task.Delay(700);
   if(!Flag("has_api_key")||apiKey.Password.Length!=0)throw new Exception("Key auto-save failed");
   var keyRow=(System.Windows.Controls.Grid)((FrameworkElement)apiKey.Parent).Parent;
   var clear=(System.Windows.Controls.Button)keyRow.Children[1];
   clear.RaiseEvent(new RoutedEventArgs(System.Windows.Controls.Button.ClickEvent));
   if(Flag("has_api_key")||clear.IsEnabled)throw new Exception("Key removal failed");
   checks.Add("Cloud credential saves automatically, clears the input and supports removal");
   await selectEngine(false);await Task.Delay(280);
   if(S("engine")!="local"||model==null)throw new Exception("Switch to local failed");
   model.SelectedIndex=2;
   if(S("local_model")!="base")throw new Exception("Model auto-save failed");
   checks.Add("Local and cloud selector and model auto-save passed");
   Build();
   var download=new Dictionary<string,object>{{"model","base"},{"device","cpu"},{"phase","download"},{"percent",42}};
   snapshot["state"]="preparing";snapshot["model_task"]=download;Status();
   await Task.Delay(320);
   if(modelButton.IsEnabled||progressLabel.Text!="下载中  42%"||Math.Abs(progressFill.ActualWidth-PillWidth*.42)>1)throw new Exception("Download pill progress mismatch: "+progressLabel.Text+" width="+progressFill.ActualWidth+" enabled="+modelButton.IsEnabled);
   Screenshot("model-download.png");
   snapshot["state"]="idle";download["phase"]="error";Status();
   if(!modelButton.IsEnabled||!progressLabel.Text.Contains("重试"))throw new Exception("Retry unavailable");
   snapshot["installed"]=new[]{"base","small","qwen3-asr"};download["phase"]="ready";Status();
   if(modelButton.IsEnabled||progressLabel.Text!="模型已就绪")throw new Exception("Ready state mismatch");
   checks.Add("Download progress, retry and ready shown inside the native button");
  }
  settings["engine"]="cloud";Build();await Task.Delay(200);Screenshot("cloud-preview.png");checks.Add("Local and cloud forms render");
  File.WriteAllText(Path.Combine(CaptureDirectory,"native-checks.json"),json.Serialize(checks));Close();
 }
}
}
