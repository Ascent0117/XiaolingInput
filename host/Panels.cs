using System;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;

namespace VoiceBridge {
public partial class SettingsWindow {
 Grid Field(string label,FrameworkElement input,bool last){Grid row=Row(240);TextBlock name=Txt(label,Design.TypeBody,"Fg",false);name.Margin=new Thickness(0,Design.S16,Design.S16,Design.S16);row.Children.Add(name);input.Margin=new Thickness(0,Design.S8,0,Design.S8);Grid.SetColumn(input,1);row.Children.Add(input);if(!last){Border line=new Border{Height=1,Background=B("Line"),VerticalAlignment=VerticalAlignment.Bottom};Grid.SetColumnSpan(line,2);row.Children.Add(line);}return row;}
 Func<bool,System.Threading.Tasks.Task> selectEngine;
 void Speech(){
  Header(T("识别","Speech"));
  var segment=new Grid{Height=48,Background=Brushes.Transparent};
  var thumb=new Border{CornerRadius=new CornerRadius(12),Background=B("Surface"),HorizontalAlignment=HorizontalAlignment.Left,Margin=new Thickness(4)};
  var offset=new TranslateTransform();
  thumb.RenderTransform=offset;
  segment.Children.Add(thumb);
  var labels=new Grid();
  labels.ColumnDefinitions.Add(new ColumnDefinition());
  labels.ColumnDefinitions.Add(new ColumnDefinition());
  var local=Txt(T("本地","Local"),14,"Fg",true);
  var cloud=Txt(T("云端","Cloud"),14,"Fg",true);
  local.HorizontalAlignment=cloud.HorizontalAlignment=HorizontalAlignment.Center;
  labels.Children.Add(local);Grid.SetColumn(cloud,1);labels.Children.Add(cloud);
  segment.Children.Add(labels);
  var panel=new Border();
  Action<bool> position=delegate(bool animate){
   double distance=(segment.ActualWidth-8)/2;
   if(distance<=0)return;
   thumb.Width=distance;
   double start=offset.X;
   bool isCloud=S("engine")=="cloud";
   offset.BeginAnimation(TranslateTransform.XProperty,null);
   offset.X=isCloud?distance:0;
   local.Foreground=B(isCloud?"Muted":"Fg");cloud.Foreground=B(isCloud?"Fg":"Muted");
   if(animate&&Design.Motion)offset.BeginAnimation(TranslateTransform.XProperty,new DoubleAnimation(start,offset.X,TimeSpan.FromMilliseconds(230)){EasingFunction=new CubicEase{EasingMode=EasingMode.EaseOut},FillBehavior=FillBehavior.Stop});
  };
  segment.SizeChanged+=delegate{position(false);};
  double origin=0;
  segment.PreviewMouseLeftButtonDown+=delegate(object sender,MouseButtonEventArgs e){
   origin=e.GetPosition(segment).X;
   segment.CaptureMouse();e.Handled=true;
  };
  segment.PreviewMouseMove+=delegate(object sender,MouseEventArgs e){
   if(!segment.IsMouseCaptured)return;
   double x=e.GetPosition(segment).X;
   if(Math.Abs(x-origin)<3)return;
   offset.BeginAnimation(TranslateTransform.XProperty,null);
   offset.X=Math.Max(0,Math.Min(thumb.Width,x-4-thumb.Width/2));
  };
  selectEngine=async delegate(bool useCloud){
   string engine=useCloud?"cloud":"local";
   if(engine!=S("engine")){
    segment.IsEnabled=false;
    var patch=SpeechPatch();
    patch["engine"]=engine;
    if(await Save(patch)&&panel.IsLoaded){
     SpeechForm(panel);
     if(Design.Motion)panel.BeginAnimation(OpacityProperty,new DoubleAnimation(.5,1,TimeSpan.FromMilliseconds(180)));
    }
    segment.IsEnabled=true;
   }
   position(true);
  };
  segment.PreviewMouseLeftButtonUp+=async delegate(object sender,MouseButtonEventArgs e){
   if(!segment.IsMouseCaptured)return;
   bool useCloud=e.GetPosition(segment).X>=segment.ActualWidth/2;
   segment.ReleaseMouseCapture();e.Handled=true;
   await selectEngine(useCloud);
  };
  segment.Focusable=true;
  segment.KeyDown+=async delegate(object sender,KeyEventArgs e){
   if(e.Key==Key.Left||e.Key==Key.Right){e.Handled=true;await selectEngine(e.Key==Key.Right);}
  };
  pages.Children.Add(new Border{Background=B("Alt"),CornerRadius=new CornerRadius(16),Child=segment});
  Gap(pages,24);pages.Children.Add(panel);SpeechForm(panel);
 }
 bool Installed(string name){
  object data;
  if(!snapshot.TryGetValue("installed",out data))return name=="small"||name=="qwen3-asr";
  foreach(object value in (System.Collections.IEnumerable)data)if(Convert.ToString(value)==name)return true;
  return false;
 }
 void RefreshModels(){
  if(model==null)return;
  foreach(ComboBoxItem item in model.Items){
   string id=Convert.ToString(item.Tag);
   if(id=="custom")continue;
   string title=id=="qwen3-asr"?T("千问 ASR 0.6B","Qwen3-ASR 0.6B"):"Whisper "+id;
   string label=title+"   ·   "+(Installed(id)?T("已下载","Installed"):T("未下载","Not installed"));
   if(Convert.ToString(item.Content)!=label)item.Content=label;
  }
 }
 void SpeechForm(Border panel){
  modelButton=null;buttonError=false;
  StackPanel form=new StackPanel();model=null;device=null;modelPath=null;apiKey=null;
  if(S("engine")=="local"){
   string current=S("local_model");bool custom=Array.IndexOf(new string[]{"qwen3-asr","tiny","base","small","medium","large-v3-turbo"},current)<0;
   model=Combo(new string[]{"qwen3-asr","tiny","base","small","medium","large-v3-turbo","custom"},new string[]{"Qwen3-ASR","Whisper tiny","Whisper base","Whisper small","Whisper medium","Whisper large-v3-turbo",T("自定义","Custom")},custom?"custom":current);RefreshModels();var choice=Field(T("模型","Model"),model,false);choice.ColumnDefinitions[1].Width=new GridLength(320);form.Children.Add(choice);
   modelPath=new TextBox{Text=custom?current:""};Grid path=Field(T("模型目录","Model folder"),modelPath,false);path.Visibility=custom?Visibility.Visible:Visibility.Collapsed;form.Children.Add(path);model.SelectionChanged+=delegate{path.Visibility=Selected(model)=="custom"?Visibility.Visible:Visibility.Collapsed;};
   device=Combo(new string[]{"cpu","cuda"},new string[]{"CPU","CUDA"},S("local_device"));var deviceField=Field(T("设备","Device"),device,true);form.Children.Add(deviceField);deviceField.Visibility=current=="qwen3-asr"?Visibility.Collapsed:Visibility.Visible;Gap(form,16);
   form.Children.Add(ModelButton());
   model.SelectionChanged+=async delegate{
    deviceField.Visibility=Selected(model)=="qwen3-asr"?Visibility.Collapsed:Visibility.Visible;
    ClearButtonError();
    if(Selected(model)!="custom"||modelPath.Text.Trim()!=""){
     if(!await Save(SpeechPatch())&&panel.IsLoaded)SpeechForm(panel);
    }
   };
   device.SelectionChanged+=async delegate{ClearButtonError();if(!await Save(SpeechPatch())&&panel.IsLoaded)SpeechForm(panel);};
   modelPath.TextChanged+=delegate{ClearButtonError();};
   modelPath.LostKeyboardFocus+=async delegate{if(modelPath!=null&&modelPath.Text.Trim()!="")await Save(SpeechPatch());};
  }else{
   var header=Row(-1);
   var name=Txt(T("千问 ASR Flash","Qwen ASR Flash"),Design.TypeLabel,"Fg",true);
   name.VerticalAlignment=VerticalAlignment.Center;header.Children.Add(name);
   var get=Btn(T("获取密钥","Get key"),delegate{
    try{System.Diagnostics.Process.Start("https://help.aliyun.com/zh/model-studio/get-api-key");}
    catch{Toast(T("请打开阿里云百炼控制台","Open Alibaba Cloud Model Studio"));}
   },false);
   Grid.SetColumn(get,1);header.Children.Add(get);form.Children.Add(header);Gap(form,24);
   var line=Row(-1);
   var input=Row(320);
   var label=Txt(T("百炼密钥","DashScope key"),Design.TypeBody,"Fg",false);
   label.VerticalAlignment=VerticalAlignment.Center;input.Children.Add(label);
   var secret=apiKey=new PasswordBox();
   System.Windows.Automation.AutomationProperties.SetName(secret,label.Text);
   Grid.SetColumn(secret,1);input.Children.Add(secret);line.Children.Add(input);
   var clear=Btn(T("清除","Clear"),null,false);
   clear.Margin=new Thickness(8,0,0,0);clear.Padding=new Thickness(12,8,12,8);
   Grid.SetColumn(clear,1);line.Children.Add(clear);form.Children.Add(line);Gap(form,16);
   form.Children.Add(Txt(T("录音将发送至阿里云百炼（北京），可能产生费用。","Audio goes to Alibaba Cloud (Beijing). Charges may apply."),Design.TypeSmall,"Muted",false));
   var timer=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMilliseconds(500)};
   Action refresh=delegate{
    bool saved=Flag("has_api_key");
    label.Text=saved?T("密钥已保存","Key saved"):T("百炼密钥","DashScope key");
    clear.IsEnabled=saved||secret.Password.Length>0;
   };
   refresh();
   Func<string,System.Threading.Tasks.Task> persist=async delegate(string key){
    timer.Stop();
    if(await Save(new Dictionary<string,object>{{"api_key",key}})){
     if(demo)settings["has_api_key"]=key!="";
     if(secret.Password.Trim()==key)secret.Clear();
     refresh();
    }
   };
   secret.PasswordChanged+=delegate{timer.Stop();refresh();if(secret.Password.Trim()!="")timer.Start();};
   timer.Tick+=async delegate{timer.Stop();if(secret.IsLoaded&&secret==apiKey)await persist(secret.Password.Trim());};
   secret.LostKeyboardFocus+=async delegate{if(timer.IsEnabled)await persist(secret.Password.Trim());};
   form.Unloaded+=delegate{timer.Stop();};
   clear.Click+=async delegate{timer.Stop();secret.Clear();await persist("");};
  }
  panel.Child=Box(form,24);
  UpdateModelButton();
 }
 Dictionary<string,object> SpeechPatch(){var patch=new Dictionary<string,object>();if(model!=null){if(Selected(model)!="custom"||modelPath.Text.Trim()!="")patch["local_model"]=Selected(model)=="custom"?modelPath.Text.Trim():Selected(model);patch["local_device"]=Selected(device);}if(apiKey!=null&&apiKey.Password.Trim()!="")patch["api_key"]=apiKey.Password.Trim();return patch;}
 Button modelButton;
 Border progressFill;
 TextBlock progressLabel;
 bool requestingModel, buttonError;
 double shownWidth = -1;
 const double PillWidth = 192, PillHeight = 40;

 Button ProgressPill(out Border fill,out TextBlock label){
  var body = new Grid { Background=B("Alt"), Clip=new RectangleGeometry(new Rect(0,0,PillWidth,PillHeight),PillHeight/2,PillHeight/2) };
  fill = new Border { Background=B("Accent"), Opacity=.27, Width=0, HorizontalAlignment=HorizontalAlignment.Left };
  body.Children.Add(fill);
  label = Txt("",Design.TypeBody,"Fg",true);
  label.HorizontalAlignment=HorizontalAlignment.Center;
  body.Children.Add(label);
  return new Button { Width=PillWidth,Height=PillHeight,Content=body,Template=(ControlTemplate)FindResource("ModelPill"),HorizontalAlignment=HorizontalAlignment.Right };
 }
 Button ModelButton(){
  modelButton=ProgressPill(out progressFill,out progressLabel);
  shownWidth=-1;
  modelButton.Click+=async delegate{
   if(requestingModel)return;
   requestingModel=true;buttonError=false;UpdateModelButton();
   try{Read(await Request("prepare",new Dictionary<string,object>{{"patch",SpeechPatch()}}));}
   catch{buttonError=true;}
   finally{requestingModel=false;UpdateModelButton();}
  };
  return modelButton;
 }
 void ClearButtonError(){buttonError=false;UpdateModelButton();}
 void UpdateModelButton(){
  if(modelButton==null||page!="speech"||model==null||device==null)return;
  RefreshModels();
  string selection=Selected(model);
  string name=selection=="custom"?modelPath.Text.Trim():selection;
  object value;
  var task=snapshot.TryGetValue("model_task",out value)?value as Dictionary<string,object>:null;
  bool matches=task!=null&&task.ContainsKey("model")&&Convert.ToString(task["model"])==name&&Convert.ToString(task["device"])==Selected(device);
  string phase=matches?Convert.ToString(task["phase"]):"";
  int percent=matches?Convert.ToInt32(task["percent"]):-1;
  string state=snapshot.ContainsKey("state")?Convert.ToString(snapshot["state"]):"idle";
  bool busy=requestingModel||state=="preparing";
  model.IsEnabled=device.IsEnabled=modelPath.IsEnabled=!busy;
  if(phase=="ready"&&selection!="custom"&&!Installed(name))phase="";
  if(requestingModel)phase="checking";
  if(buttonError)phase="error";
  string label;
  switch(phase){
   case "checking":label=T("检查模型…","Checking model…");break;
   case "download":label=T("下载中","Downloading")+(percent>=0?"  "+percent+"%":"…");break;
   case "loading":label=T("加载中…","Loading…");break;
   case "ready":label=T("模型已就绪","Model ready");break;
   case "error":label=T("失败 · 重试","Failed · Retry");break;
   default:label=Installed(name)||selection=="custom"?T("加载模型","Load model"):T("下载模型","Download model");break;
  }
  modelButton.IsEnabled=!busy&&state=="idle"&&phase!="ready"&&name!="";
  progressLabel.Text=label;
  System.Windows.Automation.AutomationProperties.SetName(modelButton,label);
  double width=phase=="ready"||phase=="loading"?PillWidth:phase=="download"&&percent>=0?PillWidth*percent/100:0;
  SetPillWidth(progressFill,width,ref shownWidth);
 }
 void SetPillWidth(Border fill,double width,ref double shownWidth){
  if(width!=shownWidth){
   double start=fill.Width;
   fill.BeginAnimation(FrameworkElement.WidthProperty,null);
   fill.Width=width;
   if(Design.Motion&&shownWidth>=0&&width>start)fill.BeginAnimation(FrameworkElement.WidthProperty,new DoubleAnimation(start,width,TimeSpan.FromMilliseconds(240)){EasingFunction=new CubicEase{EasingMode=EasingMode.EaseOut},FillBehavior=FillBehavior.Stop});
   shownWidth=width;
  }
 }
 void Themes(){
  Header(T("主题","Theme"));pages.Children.Add(Txt(T("外观","Appearance"),Design.TypeSmall,"Muted",false));Gap(pages,16);
  Grid modes=new Grid();for(int i=0;i<3;i++)modes.ColumnDefinitions.Add(new ColumnDefinition());string[] ids={"system","light","dark"},labels={T("跟随系统","System"),T("浅色","Light"),T("深色","Dark")};
  for(int i=0;i<3;i++){string id=ids[i];StackPanel body=new StackPanel();body.Children.Add(Mini(id));TextBlock title=Txt(labels[i],Design.TypeSmall,"Fg",false);title.Margin=new Thickness(0,Design.S16,0,0);body.Children.Add(title);TiltCard card=Card(body,Design.AppearanceHeight,Design.S16);card.Radius=24;card.Margin=new Thickness(i==0?0:8,0,i==2?0:8,0);card.Cursor=Cursors.Arrow;card.Clicked+=delegate{ChangeVisual("theme_mode",id,card);};themes[id]=card;Grid.SetColumn(card,i);modes.Children.Add(card);}pages.Children.Add(modes);Gap(pages,32);pages.Children.Add(Txt(T("色彩","Color"),Design.TypeSmall,"Muted",false));Gap(pages,16);
  Grid colors=new Grid();for(int i=0;i<4;i++)colors.ColumnDefinitions.Add(new ColumnDefinition());string[] names={"mint","blue","dusk","graphite"},titles={T("晴空","Sky"),T("海盐","Sea"),T("紫藤","Lilac"),T("石墨","Graphite")};string[][] tones={new string[]{"#DEEAFD","#92BDF9","#356BCB"},new string[]{"#D9F3EE","#7ED9CF","#137C79"},new string[]{"#EEE6FF","#CDAAFF","#8055B9"},new string[]{"#E4E5E8","#AAAEB8","#626874"}};
  for(int i=0;i<4;i++){string id=names[i];StackPanel body=new StackPanel();StackPanel swatches=new StackPanel{Orientation=Orientation.Horizontal};foreach(string color in tones[i])swatches.Children.Add(new Border{Width=24,Height=24,CornerRadius=new CornerRadius(12),Background=(Brush)new BrushConverter().ConvertFromString(color),Margin=new Thickness(0,0,Design.S4,0)});body.Children.Add(swatches);TextBlock title=Txt(titles[i],Design.TypeSmall,"Fg",false);title.Margin=new Thickness(0,Design.S16,0,0);body.Children.Add(title);TiltCard card=Card(body,Design.CardHeight,Design.S16);card.Radius=16;card.Margin=new Thickness(i==0?0:8,0,i==3?0:8,0);card.Cursor=Cursors.Arrow;card.Clicked+=delegate{ChangeVisual("palette",id,card);};palettes[id]=card;Grid.SetColumn(card,i);colors.Children.Add(card);}pages.Children.Add(colors);Highlight();
 }
 Border Mini(string mode){
  bool dark=mode=="dark";Grid frame=new Grid{Height=112,Background=(Brush)new BrushConverter().ConvertFromString(dark?"#202329":"#F8F9FB")};frame.ColumnDefinitions.Add(new ColumnDefinition{Width=new GridLength(32)});frame.ColumnDefinitions.Add(new ColumnDefinition());
  if(mode=="system"){Border half=new Border{Width=48,Background=(Brush)new BrushConverter().ConvertFromString("#202329"),HorizontalAlignment=HorizontalAlignment.Right};Grid.SetColumn(half,1);frame.Children.Add(half);}
  StackPanel sidebar=new StackPanel{Background=(Brush)new BrushConverter().ConvertFromString(dark?"#191C21":"#EDF0F4")};sidebar.Children.Add(new Border{Width=8,Height=8,CornerRadius=new CornerRadius(2),Background=B("Accent"),Margin=new Thickness(Design.S8,Design.S16,Design.S8,Design.S8),HorizontalAlignment=HorizontalAlignment.Left});for(int i=0;i<2;i++)sidebar.Children.Add(new Border{Width=16,Height=4,CornerRadius=new CornerRadius(2),Background=Brushes.Gray,Opacity=.3,Margin=new Thickness(Design.S8,0,Design.S8,Design.S8)});frame.Children.Add(sidebar);
  StackPanel main=new StackPanel{Margin=new Thickness(Design.S8,Design.S16,Design.S8,Design.S8)};main.Children.Add(new Border{Width=32,Height=4,CornerRadius=new CornerRadius(2),Background=Brushes.Gray,Opacity=.5,HorizontalAlignment=HorizontalAlignment.Left});main.Children.Add(new Border{Width=48,Height=4,CornerRadius=new CornerRadius(2),Background=Brushes.Gray,Opacity=.25,HorizontalAlignment=HorizontalAlignment.Left,Margin=new Thickness(0,Design.S8,0,Design.S8)});main.Children.Add(new Border{Height=32,CornerRadius=new CornerRadius(Design.R8),Background=(Brush)new BrushConverter().ConvertFromString(dark?"#30353E":"#FFFFFF")});main.Children.Add(new Border{Width=32,Height=8,CornerRadius=new CornerRadius(4),Background=B("Accent"),HorizontalAlignment=HorizontalAlignment.Right,Margin=new Thickness(0,Design.S8,0,0)});Grid.SetColumn(main,1);frame.Children.Add(main);
  frame.SizeChanged+=delegate{frame.Clip=new RectangleGeometry(new Rect(0,0,frame.ActualWidth,frame.ActualHeight),8,8);};
  return new Border{CornerRadius=new CornerRadius(Design.Inner(24,16)),BorderBrush=B("Line"),BorderThickness=new Thickness(1),Child=frame,ClipToBounds=true};
 }
 async void ChangeVisual(string key,string value,FrameworkElement origin){if(saving||S(key)==value)return;string old=S(key);Point point=origin.TranslatePoint(new Point(origin.ActualWidth/2,origin.ActualHeight/2),root);Reveal(delegate{settings[key]=value;ApplyTheme();Highlight();},point);if(!await Save(new Dictionary<string,object>{{key,value}})){settings[key]=old;ApplyTheme();Highlight();}}
 void Highlight(){Highlight(themes,S("theme_mode"));Highlight(palettes,S("palette"));}
 void Highlight(Dictionary<string,TiltCard> cards,string selected){
  foreach(var card in cards){
   card.Value.CardBrush=B("Surface");
   var mark=Glyph("\uE73E",16);
   mark.Foreground=B("Accent");
   card.Value.MarkSelected(card.Key==selected?mark:null);
  }
 }
 void Reveal(Action change,Point origin){
  // Keep pointer highlights out of the bitmap used for the theme transition.
  foreach(var card in themes.Values)card.ResetEffects();
  foreach(var card in palettes.Values)card.ResetEffects();
  if(transition!=null){root.Children.Remove(transition);transition=null;}if(!Design.Motion||root.ActualWidth<=0||root.ActualHeight<=0){change();return;}
  Matrix dpi=PresentationSource.FromVisual(this).CompositionTarget.TransformToDevice;RenderTargetBitmap bitmap=new RenderTargetBitmap((int)Math.Ceiling(root.ActualWidth*dpi.M11),(int)Math.Ceiling(root.ActualHeight*dpi.M22),96*dpi.M11,96*dpi.M22,PixelFormats.Pbgra32);bitmap.Render(root);bitmap.Freeze();change();
  EllipseGeometry hole=new EllipseGeometry(origin,0,0);Image overlay=new Image{Source=bitmap,Stretch=Stretch.Fill,IsHitTestVisible=false,Clip=new CombinedGeometry(GeometryCombineMode.Exclude,new RectangleGeometry(new Rect(0,0,root.ActualWidth,root.ActualHeight)),hole)};transition=overlay;Grid.SetColumnSpan(overlay,2);Panel.SetZIndex(overlay,100);root.Children.Add(overlay);
  double radius=Math.Sqrt(root.ActualWidth*root.ActualWidth+root.ActualHeight*root.ActualHeight);DoubleAnimation animation=new DoubleAnimation(0,radius,TimeSpan.FromMilliseconds(560)){EasingFunction=new CubicEase{EasingMode=EasingMode.EaseOut}};animation.Completed+=delegate{root.Children.Remove(overlay);if(transition==overlay)transition=null;};hole.BeginAnimation(EllipseGeometry.RadiusXProperty,animation);hole.BeginAnimation(EllipseGeometry.RadiusYProperty,animation);
 }
 Button updateButton;
 Border updateFill;
 TextBlock updateLabel;
 double updateWidth=-1;
 bool sendingUpdate;
 void RenderUpdate(){
  if(page!="preferences"||updateButton==null)return;
  object data;
  var task=snapshot.TryGetValue("update",out data)?data as Dictionary<string,object>:null;
  string phase=task!=null&&task.ContainsKey("phase")?Convert.ToString(task["phase"]):"idle";
  int percent=task!=null&&task.ContainsKey("percent")?Convert.ToInt32(task["percent"]):0;
  bool idle=!snapshot.ContainsKey("state")||Convert.ToString(snapshot["state"])=="idle";
  string label;
  switch(phase){
   case "checking":label=T("正在检查…","Checking…");break;
   case "download":label=T("下载中","Downloading")+"  "+percent+"%";break;
   case "verify":label=T("正在校验…","Verifying…");break;
   case "ready":label=T("安装更新","Install update");break;
   case "installing":label=T("正在安装…","Installing…");break;
   case "current":label=T("已是最新版","Up to date");break;
   case "error":label=T("失败 · 重试","Failed · Retry");break;
   default:label=T("检查更新","Check for updates");break;
  }
  updateButton.Tag=phase;
  updateButton.IsEnabled=!sendingUpdate&&(phase=="idle"||phase=="current"||phase=="error"||(phase=="ready"&&idle));
  updateLabel.Text=label;
  System.Windows.Automation.AutomationProperties.SetName(updateButton,label);
  SetPillWidth(updateFill,PillWidth*percent/100,ref updateWidth);
 }
 ComboBox translation;
 void Preferences(){
  Header(T("偏好","Preferences"));StackPanel list=new StackPanel();JellyToggle startup=Toggle(Flag("autostart"),T("开机启动","Launch at login"));startup.Changed+=async delegate(bool value){startup.IsEnabled=false;if(!await Save(new Dictionary<string,object>{{"autostart",value}}))startup.Value=!value;startup.IsEnabled=true;};list.Children.Add(PrefRow(T("开机启动","Launch at login"),startup,false));
  ComboBox locale=Combo(new string[]{"auto","zh","en"},new string[]{T("跟随系统","System"),"简体中文","English"},S("locale"));locale.SelectionChanged+=async delegate{locale.IsEnabled=false;if(await Save(new Dictionary<string,object>{{"locale",Selected(locale)}}))Build();locale.IsEnabled=true;};list.Children.Add(PrefRow(T("语言","Language"),locale,false));
  ComboBox language=Combo(new string[]{"system","zh","en","ja","ko","fr","de","es","pt","ru","ar","hi","it",""},new string[]{T("跟随系统","System"),"中文","English","日本語","한국어","Français","Deutsch","Español","Português","Русский","العربية","हिन्दी","Italiano",T("自动","Auto")},S("language"));language.SelectionChanged+=async delegate{language.IsEnabled=false;string old=S("language");if(!await Save(new Dictionary<string,object>{{"language",Selected(language)}})){foreach(ComboBoxItem item in language.Items)if(Convert.ToString(item.Tag)==old)language.SelectedItem=item;}language.IsEnabled=true;};list.Children.Add(PrefRow(T("优先语言","Preferred language"),language,false));
  translation=Combo(new[]{"en","zh","ja","ko","fr","de","es","pt","ru","ar","hi","it"},
    new[]{"English","简体中文","日本語","한국어","Français","Deutsch","Español","Português","Русский","العربية","हिन्दी","Italiano"},S("translation_target"));
  translation.SelectionChanged+=async delegate(object sender,SelectionChangedEventArgs e){
    var field=(ComboBox)sender;
    field.IsEnabled=false;
    if(!await Save(new Dictionary<string,object>{{"translation_target",Selected(field)}}))Build();
    field.IsEnabled=true;
  };
  if(EditorReady)list.Children.Add(PrefRow(T("翻译为","Translate to"),translation,false));
  var punctuation=Combo(new string[]{"full","omit","spaces"},new string[]{T("完整标点","Full punctuation"),T("省略句末标点","Omit final mark"),T("标点换空格","Use spaces")},S("punctuation"));
  punctuation.SelectionChanged+=async delegate{punctuation.IsEnabled=false;if(!await Save(new Dictionary<string,object>{{"punctuation",Selected(punctuation)}})){Build();return;}punctuation.IsEnabled=true;};
  list.Children.Add(PrefRow(T("标点","Punctuation"),punctuation,false));
  var live=Toggle(Flag("live_input"),T("边说边输","Live input"));
  live.Changed+=async delegate(bool v){live.IsEnabled=false;if(!await Save(new Dictionary<string,object>{{"live_input",v}}))live.Value=!v;live.IsEnabled=true;};
  list.Children.Add(PrefRow(T("边说边输","Live input"),live,false));
  var ai=Toggle(Flag("ai_clean"),T("本地 AI 净化","Local AI cleanup"));
  ai.Changed+=async delegate(bool v){ai.IsEnabled=false;if(!await Save(new Dictionary<string,object>{{"ai_clean",v}}))ai.Value=!v;ai.IsEnabled=true;};
  if(EditorReady)list.Children.Add(PrefRow(T("本地 AI 净化","Local AI cleanup"),ai,false));
  else list.Children.Add(PrefRow(T("翻译与净化","Translation & cleanup"),Txt(T("模型缺失，请重新安装","Reinstall to restore model"),Design.TypeSmall,"Muted",false),false));
  var limit=Combo(new[]{"15","30","60","120"},new[]{T("15 秒","15 s"),T("30 秒","30 s"),T("60 秒","60 s"),T("120 秒","120 s")},S("timeout"));
  limit.SelectionChanged+=async delegate{
   limit.IsEnabled=false;
   if(!await Save(new Dictionary<string,object>{{"timeout",Int32.Parse(Selected(limit))}}))Build();
   limit.IsEnabled=true;
  };
  list.Children.Add(PrefRow(T("处理时限","Timeout"),limit,false));
  updateWidth=-1;
  updateButton=ProgressPill(out updateFill,out updateLabel);
  updateButton.Click+=async delegate{
   if(sendingUpdate)return;
   string action=Convert.ToString(updateButton.Tag)=="ready"?"install_update":"check_update";
   sendingUpdate=true;updateButton.IsEnabled=false;
   try{await Act(action);}finally{sendingUpdate=false;RenderUpdate();}
  };
  var version=System.Diagnostics.FileVersionInfo.GetVersionInfo(typeof(SettingsWindow).Assembly.Location).ProductVersion;
  list.Children.Add(PrefRow(T("小聆输入法","Xiaoling Input")+"  "+version,updateButton,true));
  pages.Children.Add(Box(list,24));
 }
 bool EditorReady {get{return demo||(snapshot.ContainsKey("editor_ready")&&Convert.ToBoolean(snapshot["editor_ready"]));}}
 Grid PrefRow(string label,FrameworkElement control,bool last){Grid row=Row(-1);row.MinHeight=56;TextBlock text=Txt(label,Design.TypeBody,"Fg",false);text.Margin=new Thickness(0,0,Design.S24,0);row.Children.Add(text);Grid.SetColumn(control,1);control.VerticalAlignment=VerticalAlignment.Center;row.Children.Add(control);if(!last){Border line=new Border{Height=1,Background=B("Line"),VerticalAlignment=VerticalAlignment.Bottom};Grid.SetColumnSpan(line,2);row.Children.Add(line);}return row;}
}
}

