using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Data;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Microsoft.Win32;
using System.Windows.Interop;

[assembly: System.Reflection.AssemblyVersion("1.0.0.0")]
[assembly: System.Reflection.AssemblyFileVersion("1.0.0.0")]
[assembly: System.Reflection.AssemblyInformationalVersion("1.0")]

namespace VoiceBridge {
public partial class SettingsWindow : Window {
 readonly HttpClient client;
 readonly JavaScriptSerializer json=new JavaScriptSerializer();
 Dictionary<string,object> settings=new Dictionary<string,object>();
 Dictionary<string,object> snapshot=new Dictionary<string,object>();
 readonly Dictionary<string,SolidColorBrush> brushes=new Dictionary<string,SolidColorBrush>();
 readonly Dictionary<string,ColorToken> colorTokens=new Dictionary<string,ColorToken>();
 readonly Dictionary<string,TiltCard> themes=new Dictionary<string,TiltCard>(),palettes=new Dictionary<string,TiltCard>();
 readonly List<JellyToggle> toggles=new List<JellyToggle>();
 Grid root;StackPanel pages;TextBlock status;Border toast;Image transition;
 string page="home",lastMessage="";bool polling,saving,closed;readonly bool demo;
 readonly DispatcherTimer pollTimer=new DispatcherTimer();
 readonly SemaphoreSlim saveGate=new SemaphoreSlim(1,1);
 ComboBox model,device;TextBox modelPath;PasswordBox apiKey;

 public SettingsWindow(string address,string token,bool demoMode){
  demo=demoMode;Title="";Width=Design.WindowWidth;Height=Design.WindowHeight;MinWidth=760;MinHeight=640;WindowStartupLocation=WindowStartupLocation.CenterScreen;
  SourceInitialized+=delegate{
   var hwnd=new WindowInteropHelper(this).Handle;
   SetProp(hwnd,"XiaolingSettings",new IntPtr(1));
   SetWindowLong(hwnd,-20,GetWindowLong(hwnd,-20)|1);
   SendMessage(hwnd,0x80,IntPtr.Zero,IntPtr.Zero);
   SendMessage(hwnd,0x80,new IntPtr(1),IntPtr.Zero);
   SetWindowPos(hwnd,IntPtr.Zero,0,0,0,0,0x37);
  };
  brandIcon=new BitmapImage(new Uri(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"xiaoling.png")));FontFamily=new FontFamily("Segoe UI, Microsoft YaHei UI");FontSize=14;UseLayoutRounding=true;SnapsToDevicePixels=true;
  foreach(string key in new string[]{"Bg","Surface","Alt","Side","Fg","Muted","Line","Accent","Soft","Ink","Pill","Off","Wave"}){colorTokens[key]=new ColorToken();brushes[key]=new SolidColorBrush();BindingOperations.SetBinding(brushes[key],SolidColorBrush.ColorProperty,new Binding("Value"){Source=colorTokens[key]});Resources[key]=brushes[key];}
  using(FileStream file=File.OpenRead(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Styles.xaml")))Resources.MergedDictionaries.Add((ResourceDictionary)XamlReader.Load(file));
  client=new HttpClient(new HttpClientHandler{UseProxy=false});client.BaseAddress=new Uri(address);client.Timeout=TimeSpan.FromSeconds(15);client.DefaultRequestHeaders.Authorization=new AuthenticationHeaderValue("Bearer",token);
  settings=new Dictionary<string,object>{{"engine","local"},{"interaction","toggle"},{"local_model","small"},{"local_device","cpu"},{"language","system"},{"translation_target","en"},{"has_api_key",false},{"theme_mode","system"},{"palette","mint"},{"capsule_size","standard"},{"locale","auto"},{"autostart",false},{"punctuation","full"},{"ai_clean",false},{"timeout",30},{"live_input",false}};
  snapshot["state"]="idle";snapshot["result"]="";ApplyTheme();Build();
  Loaded+=async delegate{try{if(!demo)Read(await Request("state",null));ApplyTheme();Build();pollTimer.Start();if(CaptureDirectory!=null)await CaptureAll();}catch(Exception e){if(CaptureDirectory!=null){File.WriteAllText(Path.Combine(CaptureDirectory,"native-error.txt"),e.ToString());Close();}else{MessageBox.Show("无法连接语音服务。 / Could not connect to VoiceBridge.");Close();}}};
  Closed+=delegate{closed=true;pollTimer.Stop();SystemEvents.UserPreferenceChanged-=SystemChanged;client.Dispose();};SystemEvents.UserPreferenceChanged+=SystemChanged;
  pollTimer.Interval=TimeSpan.FromMilliseconds(400);pollTimer.Tick+=async delegate{if(IsVisible&&!polling)await Poll();};
 }
 string S(string key){object value;return settings.TryGetValue(key,out value)?Convert.ToString(value,CultureInfo.InvariantCulture):"";}
 bool Flag(string key){object value;return settings.TryGetValue(key,out value)&&value is bool&&(bool)value;}
 bool English{get{return S("locale")=="en"||(S("locale")=="auto"&&!CultureInfo.CurrentUICulture.Name.StartsWith("zh",StringComparison.OrdinalIgnoreCase));}}
 string T(string zh,string en){return English?en:zh;}
 SolidColorBrush B(string key){return brushes[key];}
 void Read(Dictionary<string,object> data){snapshot=data;if(data.ContainsKey("settings"))settings=(Dictionary<string,object>)data["settings"];}
 async Task<Dictionary<string,object>> Request(string action,object payload){
  if(demo)return new Dictionary<string,object>{{"ok",true},{"settings",settings},{"state","idle"},{"result",""},{"message",""}};
  using(HttpResponseMessage response=payload==null?await client.GetAsync("api/"+action):await client.PostAsync("api/"+action,new StringContent(json.Serialize(payload),Encoding.UTF8,"application/json"))){
   var data=json.Deserialize<Dictionary<string,object>>(await response.Content.ReadAsStringAsync());
   if(!response.IsSuccessStatusCode||!data.ContainsKey("ok")||!(bool)data["ok"])throw new InvalidOperationException(data.ContainsKey("error")?Convert.ToString(data["error"]):"Request failed");return data;
  }
 }
 async Task<bool> Save(Dictionary<string,object> patch){
  await saveGate.WaitAsync();saving=true;
  try{if(demo){foreach(var entry in patch)settings[entry.Key]=entry.Value;}else Read(await Request("save",new Dictionary<string,object>{{"patch",patch}}));return true;}
  catch(Exception e){Toast(English?"Could not save. Finish the current task and try again.":e.Message);return false;}finally{saving=false;saveGate.Release();}
 }
 async Task Act(string action){try{snapshot=await Request(action,new Dictionary<string,object>());Status();}catch(Exception e){Toast(English?"This action could not be completed.":e.Message);}}
 async Task Poll(){polling=true;try{snapshot=await Request("state",null);Status();string message=snapshot.ContainsKey("message")?Convert.ToString(snapshot["message"]):"";if(message!=lastMessage){lastMessage=message;if(message.Contains("失败")||message.Contains("尚未")||message.Contains("变化")||message.Contains("超时")||message.Contains("只接受"))Toast(English?"Check settings or press Right Alt + Enter to retry.":message);}}catch{if(status!=null)status.Text=T("未连接","Disconnected");}finally{polling=false;}}
 bool Dark(){if(S("theme_mode")=="dark")return true;if(S("theme_mode")=="light")return false;try{return Convert.ToInt32(Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize","AppsUseLightTheme",1))==0;}catch{return false;}}
 void Paint(string key,string color){colorTokens[key].Value=(Color)ColorConverter.ConvertFromString(color);}
 void ApplyTheme(){
  bool dark=Dark();string[] keys={"Bg","Surface","Alt","Side","Fg","Muted","Line","Pill","Off"};string[] light={"#F5F8FC","#FFFFFF","#EBF2F9","#E2EDF7","#182E48","#526983","#DEE8F1","#F4F4F2","#D3D6DC"},night={"#101A27","#1B2839","#252930","#182434","#EDF0F4","#8C929D","#2B2F36","#2D2E31","#454A54"};
  for(int i=0;i<keys.Length;i++)Paint(keys[i],dark?night[i]:light[i]);
  var colors=new Dictionary<string,string[]>{{"mint",new string[]{"#356BCB","#DEEAFD","#90BFFF","#213E61"}},{"blue",new string[]{"#137C79","#D9F3EE","#7ED9CF","#1F4042"}},{"dusk",new string[]{"#8055B9","#EEE6FF","#CDAAFF","#392B50"}},{"graphite",new string[]{"#626A78","#E9EBEF","#C5CCD8","#343941"}}};
  string[] c=colors.ContainsKey(S("palette"))?colors[S("palette")]:colors["mint"];Paint("Accent",c[dark?2:0]);Paint("Soft",c[dark?3:1]);Paint("Ink",dark?"#17251E":"#FFFFFF");string[] wave=dark?new[]{"#D3DAD6","#CBD4E2","#E0D1DA","#DADADF"}:new[]{"#53615C","#4D5969","#675661","#535459"};
  int tone=Array.IndexOf(new[]{"mint","blue","dusk","graphite"},S("palette"));
  Paint("Wave",wave[Math.Max(0,tone)]);
  Paint("Side",c[dark?3:1]);
  Background=B("Bg");Foreground=B("Fg");foreach(var toggle in toggles)toggle.InvalidateVisual();
  try{int value=dark?1:0;DwmSetWindowAttribute(new System.Windows.Interop.WindowInteropHelper(this).Handle,20,ref value,4);}catch{}
 }
 void SystemChanged(object sender,UserPreferenceChangedEventArgs args){if(!closed)Dispatcher.BeginInvoke(new Action(delegate{if(S("theme_mode")=="system")ApplyTheme();}));}
 [DllImport("dwmapi.dll")]static extern int DwmSetWindowAttribute(IntPtr hwnd,int attribute,ref int value,int length);
 TextBlock Txt(string text,double size,string color,bool bold){return new TextBlock{Text=text,FontSize=size,Foreground=B(color),FontWeight=bold?FontWeights.SemiBold:FontWeights.Normal,TextWrapping=TextWrapping.Wrap,VerticalAlignment=VerticalAlignment.Center};}
 TextBlock Glyph(string glyph,double size){return new TextBlock{Text=glyph,FontFamily=new FontFamily("Segoe MDL2 Assets"),FontSize=size,Foreground=B("Muted"),VerticalAlignment=VerticalAlignment.Center,HorizontalAlignment=HorizontalAlignment.Center};}
 Button Btn(string text,Action action,bool primary){Button b=new Button{Content=text,Background=B(primary?"Accent":"Alt"),Foreground=B(primary?"Ink":"Fg"),Padding=new Thickness(Design.S24,Design.S8,Design.S24,Design.S8)};b.Click+=delegate{if(action!=null)action();};return b;}
 Border Box(UIElement body,double padding){return new Border{Background=B("Surface"),BorderBrush=B("Line"),BorderThickness=new Thickness(1),CornerRadius=new CornerRadius(Design.R24),Padding=new Thickness(padding),Child=body};}
 TiltCard Card(FrameworkElement body,double height,double padding){TiltCard card=new TiltCard{Padding=padding,Height=height,CardBrush=B("Surface"),Outline=B("Line")};card.Body=body;return card;}
 void Gap(Panel parent,double height){parent.Children.Add(new Border{Height=height});}
 Grid Row(double width){Grid row=new Grid();row.ColumnDefinitions.Add(new ColumnDefinition());row.ColumnDefinitions.Add(new ColumnDefinition{Width=width<0?GridLength.Auto:new GridLength(width)});return row;}
 ComboBox Combo(string[] values,string[] labels,string selected){ComboBox combo=new ComboBox();for(int i=0;i<values.Length;i++){ComboBoxItem item=new ComboBoxItem{Content=labels[i],Tag=values[i]};combo.Items.Add(item);if(values[i]==selected)combo.SelectedItem=item;}if(combo.SelectedIndex<0)combo.SelectedIndex=0;return combo;}
 string Selected(ComboBox combo){return combo.SelectedItem==null?"":Convert.ToString(((ComboBoxItem)combo.SelectedItem).Tag);}
 JellyToggle Toggle(bool value,string name){JellyToggle toggle=new JellyToggle{Value=value,Accent=B("Accent"),Off=B("Off"),VerticalAlignment=VerticalAlignment.Center};AutomationProperties.SetName(toggle,name);toggles.Add(toggle);return toggle;}

 readonly string[] navIds={"home","speech","themes","preferences"};
 SlidingTab marker;
 void Navigation(Grid side){
  const double pitch=56;
  int active=Array.IndexOf(navIds,page);
  double from=marker==null?active*pitch:marker.TopEdge;
  marker=new SlidingTab{Fill=B("Bg"),IsHitTestVisible=false};
  var rail=new Grid{Margin=new Thickness(16,40,0,0),VerticalAlignment=VerticalAlignment.Top,Background=Brushes.Transparent};
  Grid.SetRow(rail,1);
  side.Children.Add(rail);
  rail.Children.Add(marker);
  var stack=new StackPanel();
  rail.Children.Add(stack);
  string[] labels={T("主页","Home"),T("识别","Speech"),T("主题","Theme"),T("偏好","Preferences")};
  string[] icons={"\uE80F","\uE767","\uE790","\uE713"};
  for(int i=0;i<navIds.Length;i++){
   string id=navIds[i];
   var line=new StackPanel{Orientation=Orientation.Horizontal};
   var icon=Glyph(icons[i],16);
   icon.Foreground=B(active==i?"Accent":"Muted");
   icon.Margin=new Thickness(0,0,16,0);
   line.Children.Add(icon);
   line.Children.Add(Txt(labels[i],14,active==i?"Accent":"Fg",active==i));
   var button=Btn("",delegate{page=id;Build();},false);
   button.Background=Brushes.Transparent;
   button.HorizontalContentAlignment=HorizontalAlignment.Left;
   button.Content=line;button.Height=48;button.Margin=new Thickness(0,0,0,8);
   stack.Children.Add(button);
  }
  marker.Slide(from,active*pitch);
  double origin=0;
  int pressed=0;
  rail.PreviewMouseLeftButtonDown+=delegate(object sender,MouseButtonEventArgs e){
   origin=e.GetPosition(rail).Y;
   pressed=Math.Max(0,Math.Min(3,(int)(origin/pitch)));
   rail.CaptureMouse();e.Handled=true;
  };
  rail.PreviewMouseMove+=delegate(object sender,MouseEventArgs e){
   if(!rail.IsMouseCaptured)return;
   double y=e.GetPosition(rail).Y;
   if(Math.Abs(y-origin)>3){
    marker.Move(Math.Max(0,Math.Min(3*pitch,pressed*pitch+y-origin)));
   }
  };
  rail.PreviewMouseLeftButtonUp+=delegate(object sender,MouseButtonEventArgs e){
   if(!rail.IsMouseCaptured)return;
   double delta=e.GetPosition(rail).Y-origin;
   int choice=Math.Max(0,Math.Min(3,(int)Math.Round(pressed+delta/pitch)));
   double start=marker.TopEdge;
   rail.ReleaseMouseCapture();e.Handled=true;
   if(choice==active){marker.Slide(start,active*pitch);}
   else{page=navIds[choice];Build();}
  };
 }
 readonly BitmapImage brandIcon;
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern bool SetProp(IntPtr hwnd,string name,IntPtr value);
 [DllImport("user32.dll")]static extern int GetWindowLong(IntPtr hwnd,int index);
 [DllImport("user32.dll")]static extern int SetWindowLong(IntPtr hwnd,int index,int value);
 [DllImport("user32.dll")]static extern IntPtr SendMessage(IntPtr hwnd,int msg,IntPtr wp,IntPtr lp);
 [DllImport("user32.dll")]static extern bool SetWindowPos(IntPtr hwnd,IntPtr after,int x,int y,int width,int height,int flags);
 void Build(){
  modelButton=null;buttonError=false;toggles.Clear();themes.Clear();palettes.Clear();root=new Grid{Background=B("Bg")};root.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(Design.SidebarWidth)});root.ColumnDefinitions.Add(new ColumnDefinition());Content=root;
  Grid side=new Grid{Background=B("Side")};side.RowDefinitions.Add(new RowDefinition{Height=GridLength.Auto});side.RowDefinitions.Add(new RowDefinition());side.RowDefinitions.Add(new RowDefinition{Height=GridLength.Auto});root.Children.Add(side);
  StackPanel brand=new StackPanel{Orientation=Orientation.Horizontal,Margin=new Thickness(Design.S24,Design.S32,Design.S16,0)};brand.Children.Add(new Image{Source=brandIcon,Width=32,Height=32,Clip=new RectangleGeometry(new Rect(0,0,32,32),8,8)});TextBlock name=Txt(T("小聆输入法","Xiaoling Input"),Design.TypeLabel,"Fg",true);name.Margin=new Thickness(Design.S8,0,0,0);brand.Children.Add(name);side.Children.Add(brand);
  Navigation(side);
  StackPanel bottom=new StackPanel{Margin=new Thickness(Design.S24)};status=Txt("",Design.TypeSmall,"Muted",false);bottom.Children.Add(status);Grid.SetRow(bottom,2);side.Children.Add(bottom);
  ScrollViewer scroll=new ScrollViewer{VerticalScrollBarVisibility=ScrollBarVisibility.Auto,HorizontalScrollBarVisibility=ScrollBarVisibility.Disabled,Margin=new Thickness(0,16,0,0),PanningMode=PanningMode.VerticalOnly};Grid.SetColumn(scroll,1);root.Children.Add(scroll);pages=new StackPanel{MaxWidth=720,Margin=new Thickness(40,16,40,16)};scroll.Content=pages;
  if(page=="home")Home();else if(page=="speech")Speech();else if(page=="themes")Themes();else Preferences();Status();
  if(Design.Motion){
   var duration=TimeSpan.FromMilliseconds(180);
   var ease=new CubicEase{EasingMode=EasingMode.EaseOut};
   pages.BeginAnimation(OpacityProperty,new DoubleAnimation(.2,1,duration){EasingFunction=ease});
  }
 }
 void Header(string title){pages.Children.Add(Txt(title,Design.TypeTitle,"Fg",true));Gap(pages,24);}
 void Home(){
  Header(T("语音输入","Dictation"));
  Grid body=new Grid();body.RowDefinitions.Add(new RowDefinition{Height=GridLength.Auto});body.RowDefinitions.Add(new RowDefinition());body.RowDefinitions.Add(new RowDefinition{Height=GridLength.Auto});Grid top=Row(-1);top.Children.Add(Txt(T("录音指示","Recording indicator"),Design.TypeSmall,"Muted",false));TextBlock preview=Txt(T("预览","Preview"),Design.TypeSmall,"Muted",false);Grid.SetColumn(preview,1);top.Children.Add(preview);body.Children.Add(top);
  var bars=new VoicePreview{Ink=B("Wave"),VerticalAlignment=VerticalAlignment.Center,HorizontalAlignment=HorizontalAlignment.Center};
  const double scale=1.5;Border pill=new Border{LayoutTransform=new ScaleTransform(scale,scale),Width=72,Height=16,CornerRadius=new CornerRadius(8),Background=B("Pill"),Child=bars,HorizontalAlignment=HorizontalAlignment.Center,VerticalAlignment=VerticalAlignment.Center};Grid.SetRow(pill,1);body.Children.Add(pill);
  TextBlock hint=Txt(InteractionHint(),Design.TypeSmall,"Muted",false);hint.TextAlignment=TextAlignment.Center;Grid.SetRow(hint,2);body.Children.Add(hint);TiltCard hero=Card(body,Design.HeroHeight,Design.S24);hero.Cursor=Cursors.Arrow;hero.Clicked+=async delegate{await Act("preview");};pages.Children.Add(hero);Gap(pages,16);
  Grid cards=new Grid();cards.ColumnDefinitions.Add(new ColumnDefinition());cards.ColumnDefinitions.Add(new ColumnDefinition());Grid engineBody=Row(-1);StackPanel engineText=new StackPanel();engineText.Children.Add(Txt(T("识别","Speech"),Design.TypeSmall,"Muted",false));TextBlock summary=Txt(S("engine")=="cloud"?T("云端","Cloud"):T("本地","Local"),Design.TypeLabel,"Fg",true);summary.Margin=new Thickness(0,Design.S4,0,0);engineText.Children.Add(summary);engineBody.Children.Add(engineText);TextBlock arrow=Glyph("\uE76C",16);Grid.SetColumn(arrow,1);engineBody.Children.Add(arrow);TiltCard engine=Card(engineBody,112,24);engine.Margin=new Thickness(0,0,Design.S8,0);engine.Cursor=Cursors.Arrow;engine.Clicked+=delegate{page="speech";Build();};cards.Children.Add(engine);
  Grid holdBody=Row(-1);StackPanel label=new StackPanel();label.Children.Add(Txt(T("说话方式","Interaction"),Design.TypeSmall,"Muted",false));TextBlock holdText=Txt(T("按住说","Hold to talk"),Design.TypeLabel,"Fg",true);holdText.Margin=new Thickness(0,Design.S4,Design.S16,0);label.Children.Add(holdText);holdBody.Children.Add(label);JellyToggle hold=Toggle(S("interaction")=="hold",T("按住说","Hold to talk"));Grid.SetColumn(hold,1);holdBody.Children.Add(hold);hold.Changed+=async delegate(bool value){hold.IsEnabled=false;bool ok=await Save(new Dictionary<string,object>{{"interaction",value?"hold":"toggle"}});hold.IsEnabled=true;if(!ok)hold.Value=!value;hint.Text=InteractionHint();};TiltCard holdCard=Card(holdBody,112,24);holdCard.Margin=new Thickness(Design.S8,0,0,0);Grid.SetColumn(holdCard,1);cards.Children.Add(holdCard);pages.Children.Add(cards);Gap(pages,16);
  var keys=new StackPanel();
  keys.Children.Add(PrefRow(T("语音输入","Dictation"),KeyCap(T("右 Alt","Right Alt")),false));
  if(EditorReady)keys.Children.Add(PrefRow(T("按住翻译","Hold to translate"),KeyCap(T("右 Alt  +  M","Right Alt  +  M")),false));
  keys.Children.Add(PrefRow(T("补输上次文字","Insert last text"),KeyCap(T("右 Alt  +  回车","Right Alt  +  Enter")),true));
  pages.Children.Add(Box(keys,16));
 }
 Border KeyCap(string key){
  return new Border{CornerRadius=new CornerRadius(8),Padding=new Thickness(12,4,12,4),Background=B("Alt"),Child=Txt(key,Design.TypeSmall,"Fg",true)};
 }
 string InteractionHint(){return S("interaction")=="hold"?T("按住右 Alt 说话，松开后输入","Hold Right Alt to speak, release to type"):T("按右 Alt 开始，再按一次结束","Press Right Alt to start, press again to finish");}
 void Status(){UpdateModelButton();RenderUpdate();if(status==null)return;string state=snapshot.ContainsKey("state")?Convert.ToString(snapshot["state"]):"idle";status.Visibility=state=="preparing"?Visibility.Hidden:Visibility.Visible;bool paused=snapshot.ContainsKey("paused")&&(bool)snapshot["paused"];status.Text=paused?T("已暂停","Paused"):state=="idle"?T("● 就绪","● Ready"):state=="recording"?T("● 正在聆听","● Listening"):T("● 处理中","● Working");}
 void Toast(string message){if(root==null)return;if(toast!=null)root.Children.Remove(toast);TextBlock text=Txt(message,Design.TypeSmall,"Fg",false);text.MaxWidth=480;toast=new Border{Background=B("Surface"),BorderBrush=B("Line"),BorderThickness=new Thickness(1),CornerRadius=new CornerRadius(Design.R16),Padding=new Thickness(Design.S24,Design.S16,Design.S24,Design.S16),Child=text,VerticalAlignment=VerticalAlignment.Bottom,HorizontalAlignment=HorizontalAlignment.Center,Margin=new Thickness(Design.S24),IsHitTestVisible=false};Grid.SetColumnSpan(toast,2);Panel.SetZIndex(toast,200);root.Children.Add(toast);Border shown=toast;DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromSeconds(4)};timer.Tick+=delegate{timer.Stop();root.Children.Remove(shown);};timer.Start();}
 [STAThread]public static void Main(string[] args){if(args.Length<2)return;int capture=Array.IndexOf(args,"--capture");if(capture>=0&&args.Length>capture+1){CaptureDirectory=args[capture+1];Directory.CreateDirectory(CaptureDirectory);}new Application().Run(new SettingsWindow(args[0],args[1],Array.IndexOf(args,"--demo")>=0));}
}
}
