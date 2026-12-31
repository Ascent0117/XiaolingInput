using System;
using System.Diagnostics;
using System.ComponentModel;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Automation.Peers;
using System.Windows.Automation.Provider;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Media3D;

namespace VoiceBridge {
    internal sealed class ColorToken : INotifyPropertyChanged {
        private Color color=Colors.Transparent;
        public Color Value {get{return color;}set{color=value;if(PropertyChanged!=null)PropertyChanged(this,new PropertyChangedEventArgs("Value"));}}
        public event PropertyChangedEventHandler PropertyChanged;
    }
    internal static class Design {
        public const double S4=4, S8=8, S16=16, S24=24, S32=32, S40=40, S48=48, S64=64;
        public const double R8=8, R16=16, R24=24;
        public const double TypeSmall=12, TypeBody=14, TypeLabel=16, TypeLarge=24, TypeTitle=32;
        public const double WindowWidth=944, WindowHeight=744, SidebarWidth=192, HeroHeight=208, CardHeight=112, AppearanceHeight=200;
        public const double ToggleWidth=56, ToggleHeight=S32, KnobSize=S24, KnobInset=S4;
        public const double ToggleTravel=ToggleWidth-KnobSize-2*KnobInset, KnobRadius=KnobSize/2, TrackRadius=ToggleHeight/2;
        public static double Inner(double outer, double padding) { return Math.Max(0,outer-padding); }
        public static double Spring(double t) { return t>=1 ? 1 : 1-Math.Exp(-7*t)*(Math.Cos(11*t)+7.0/11*Math.Sin(11*t)); }
        internal static bool ForceMotion=false;
        public static bool Motion { get { return ForceMotion||SystemParameters.ClientAreaAnimation; } }
    }

    public sealed class JellyToggle : FrameworkElement {
        private bool value, dragging, pressed, animating;
        private double position, stretch, originX, originPosition, from, target;
        private Stopwatch watch = new Stopwatch();
        private bool elongate;
        public event Action<bool> Changed;
        public Brush Accent { get; set; }
        public Brush Off { get; set; }
        public bool Value { get { return value; } set { StopAnimation();this.value=value;position=value?1:0;stretch=0;InvalidateVisual(); } }
        public JellyToggle() {
            Width=Design.ToggleWidth;Height=Design.ToggleHeight;Focusable=true;FocusVisualStyle=null;Cursor=Cursors.Arrow;
            AutomationProperties.SetName(this,"Switch");
            Unloaded += delegate { CompositionTarget.Rendering -= Frame; };
            IsEnabledChanged += delegate { InvalidateVisual(); };
        }
        protected override AutomationPeer OnCreateAutomationPeer() { return new JellyPeer(this); }
        protected override void OnRender(DrawingContext dc) {
            Color a=((SolidColorBrush)(Accent??Brushes.SeaGreen)).Color;
            Color b=((SolidColorBrush)(Off??Brushes.LightGray)).Color;
            double p=Math.Max(0,Math.Min(1,position));
            Color blend=Color.FromRgb((byte)(b.R+(a.R-b.R)*p),(byte)(b.G+(a.G-b.G)*p),(byte)(b.B+(a.B-b.B)*p));
            dc.PushOpacity(IsEnabled?1:.45);
            dc.DrawRoundedRectangle(new SolidColorBrush(blend),null,new Rect(0,0,Design.ToggleWidth,Design.ToggleHeight),Design.TrackRadius,Design.TrackRadius);
            double width=Design.KnobSize*(1+stretch),x=Design.KnobInset+Design.ToggleTravel*position-(width-Design.KnobSize)/2;
            dc.DrawRoundedRectangle(new SolidColorBrush(Color.FromArgb(20,0,0,0)),null,new Rect(x,5,width,24),12,12);
            dc.DrawRoundedRectangle(Brushes.White,null,new Rect(x,Design.KnobInset,width,Design.KnobSize),Design.KnobRadius,Design.KnobRadius);
            if(IsKeyboardFocused && InputManager.Current.MostRecentInputDevice is KeyboardDevice) dc.DrawRoundedRectangle(null,new Pen(Accent??Brushes.SeaGreen,1),new Rect(-4,-4,64,40),20,20);
            dc.Pop();
        }
        protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e) {
            if(!IsEnabled)return;
            Focus(); CaptureMouse(); pressed=true; dragging=false; originX=e.GetPosition(this).X; originPosition=position;
            StopAnimation(); e.Handled=true;
        }
        protected override void OnMouseMove(MouseEventArgs e) {
            if(!pressed)return;
            double delta=e.GetPosition(this).X-originX;
            if(Math.Abs(delta)>=4)dragging=true;
            if(dragging) { position=Math.Max(0,Math.Min(1,originPosition+delta/24)); stretch=0; InvalidateVisual(); }
            e.Handled=true;
        }
        protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e) {
            if(!pressed)return;
            bool next=dragging?position>=.5:!value;
            bool allowStretch=!dragging;
            pressed=false; ReleaseMouseCapture(); Set(next,allowStretch,true); e.Handled=true;
        }
        protected override void OnLostMouseCapture(MouseEventArgs e) {
            if(pressed) { pressed=false; Set(position>=.5,false,true); }
        }
        protected override void OnTouchDown(TouchEventArgs e){
            if(!IsEnabled)return;Focus();pressed=true;dragging=false;originX=e.GetTouchPoint(this).Position.X;originPosition=position;StopAnimation();e.TouchDevice.Capture(this);e.Handled=true;
        }
        protected override void OnTouchMove(TouchEventArgs e){
            if(!pressed)return;double delta=e.GetTouchPoint(this).Position.X-originX;if(Math.Abs(delta)>=4)dragging=true;if(dragging){position=Math.Max(0,Math.Min(1,originPosition+delta/24));stretch=0;InvalidateVisual();}e.Handled=true;
        }
        protected override void OnTouchUp(TouchEventArgs e){
            if(!pressed)return;bool next=dragging?position>=.5:!value;bool allowStretch=!dragging;pressed=false;e.TouchDevice.Capture(null);Set(next,allowStretch,true);e.Handled=true;
        }
        protected override void OnKeyDown(KeyEventArgs e) {
            if(e.Key==Key.Space||e.Key==Key.Enter) { Set(!value,true,true); e.Handled=true; }
            base.OnKeyDown(e);
        }
        protected override void OnGotKeyboardFocus(KeyboardFocusChangedEventArgs e) { InvalidateVisual();base.OnGotKeyboardFocus(e); }
        protected override void OnLostKeyboardFocus(KeyboardFocusChangedEventArgs e) { InvalidateVisual();base.OnLostKeyboardFocus(e); }
        public void Toggle() { Set(!value,true,true); }
        private void Set(bool next,bool allowStretch,bool notify) {
            bool old=value; value=next; from=position;target=next?1:0;elongate=allowStretch;stretch=0;
            StopAnimation();
            if(Design.Motion) { animating=true;watch.Restart();CompositionTarget.Rendering+=Frame; }
            else { position=target;InvalidateVisual(); }
            if(old!=next) {
                AutomationPeer peer=UIElementAutomationPeer.FromElement(this);
                if(peer!=null)peer.RaisePropertyChangedEvent(TogglePatternIdentifiers.ToggleStateProperty,old?ToggleState.On:ToggleState.Off,next?ToggleState.On:ToggleState.Off);
                if(notify&&Changed!=null)Changed(next);
            }
        }
        private void StopAnimation() { if(animating)CompositionTarget.Rendering-=Frame; animating=false; }
        private void Frame(object sender,EventArgs e) {
            double t=Math.Min(1,watch.Elapsed.TotalMilliseconds/350);
            position=from+(target-from)*Design.Spring(t);
            stretch=elongate ? .35*Math.Pow(Math.Sin(Math.PI*t),1.4) : 0;
            if(t>=1) { position=target;stretch=0;StopAnimation(); }
            InvalidateVisual();
        }
    }
    internal sealed class JellyPeer : FrameworkElementAutomationPeer,IToggleProvider {
        public JellyPeer(JellyToggle owner):base(owner){}
        protected override string GetClassNameCore(){return "JellyToggle";}
        protected override AutomationControlType GetAutomationControlTypeCore(){return AutomationControlType.CheckBox;}
        public override object GetPattern(PatternInterface patternInterface){return patternInterface==PatternInterface.Toggle?this:base.GetPattern(patternInterface);}
        public void Toggle(){((JellyToggle)Owner).Toggle();}
        public ToggleState ToggleState{get{return ((JellyToggle)Owner).Value?ToggleState.On:ToggleState.Off;}}
    }

    public sealed class TiltCard : Grid {
        private readonly Border border;
        private readonly Grid face;
        private readonly RadialGradientBrush light=new RadialGradientBrush(Color.FromArgb(52,195,223,255),Colors.Transparent);
        private readonly Border reflection;
        private readonly Viewport3D viewport;
        private readonly Viewport2DVisual3D visual;
        private readonly AxisAngleRotation3D rx=new AxisAngleRotation3D(new Vector3D(1,0,0),0);
        private readonly AxisAngleRotation3D ry=new AxisAngleRotation3D(new Vector3D(0,1,0),0);
        private Stopwatch clock=new Stopwatch();
        private double initialX,initialY;
        private bool returning,pressed;
        private Point down;
        public event Action Clicked;
        private static TiltCard activeCard;
        private readonly System.Windows.Threading.DispatcherTimer pointerTimer =
            new System.Windows.Threading.DispatcherTimer { Interval=TimeSpan.FromMilliseconds(32) };
        private struct ScreenPoint { public int X,Y; }
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool GetCursorPos(out ScreenPoint point);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern IntPtr WindowFromPoint(ScreenPoint point);
        private Window owner;
        internal bool HasGlow { get { return reflection.Opacity>0; } }
        public void Invoke(){
            ResetEffects();
            if(Clicked!=null)Clicked();
        }
        public FrameworkElement Body { set { value.Margin=new Thickness(Padding); face.Children.Insert(0,value); } }
        public double Padding { get; set; }
        private FrameworkElement selection;
        internal void MarkSelected(FrameworkElement mark){
            if(selection!=null)face.Children.Remove(selection);
            selection=mark;
            if(mark==null)return;
            mark.IsHitTestVisible=false;
            mark.HorizontalAlignment=HorizontalAlignment.Right;
            mark.VerticalAlignment=VerticalAlignment.Bottom;
            mark.Margin=new Thickness(Padding);
            face.Children.Add(mark);
        }
        public double Radius { get {return border.CornerRadius.TopLeft;} set { border.CornerRadius=new CornerRadius(value); reflection.CornerRadius=new CornerRadius(Math.Max(0,value-1)); } }
        public Brush CardBrush { get {return border.Background;} set {border.Background=value;} }
        public Brush Outline { set {border.BorderBrush=value;} }
        public TiltCard() {
            Padding=24;MinHeight=48;ClipToBounds=false;Focusable=true;
            face=new Grid();
            light.RadiusX=.65;light.RadiusY=.85;
            reflection=new Border{Background=light,CornerRadius=new CornerRadius(23),IsHitTestVisible=false,Opacity=0};
            reflection.Margin=new Thickness(1);
            reflection.Visibility=Visibility.Hidden;
            border=new Border { CornerRadius=new CornerRadius(24),BorderThickness=new Thickness(1),Child=face,Background=Brushes.White,BorderBrush=Brushes.LightGray };
            viewport=new Viewport3D { ClipToBounds=false,Camera=new PerspectiveCamera(new Point3D(0,0,3),new Vector3D(0,0,-1),new Vector3D(0,1,0),45) };
            DiffuseMaterial material=new DiffuseMaterial(Brushes.White);
            Viewport2DVisual3D.SetIsVisualHostMaterial(material,true);
            var frame=new Border{Background=Brushes.Transparent,Padding=new Thickness(4),Child=border};
            visual=new Viewport2DVisual3D { Material=material,Visual=frame };
            Transform3DGroup transform=new Transform3DGroup();transform.Children.Add(new RotateTransform3D(rx));transform.Children.Add(new RotateTransform3D(ry));visual.Transform=transform;
            viewport.Children.Add(visual);
            viewport.Children.Add(new ModelVisual3D {Content=new AmbientLight(Colors.White)});
            var canvas=new Canvas{ClipToBounds=false};
            Children.Add(canvas);
            // Keep transient light out of the texture cached by Viewport2DVisual3D.
            Children.Add(reflection);
            canvas.Children.Add(viewport);
            Canvas.SetLeft(viewport,-32);
            Canvas.SetTop(viewport,-32);
            SizeChanged+=delegate {
                if(ActualWidth<=0||ActualHeight<=0)return;
                viewport.Width=ActualWidth+64;viewport.Height=ActualHeight+64;
                border.Width=ActualWidth;border.Height=ActualHeight;
                frame.Width=ActualWidth+8;frame.Height=ActualHeight+8;
                double half=3*Math.Tan(Math.PI/8)*frame.Width/viewport.Width,v=half*frame.Height/frame.Width;
                visual.Geometry=new MeshGeometry3D {
                    Positions=new Point3DCollection(new Point3D[]{new Point3D(-half,-v,0),new Point3D(half,-v,0),new Point3D(half,v,0),new Point3D(-half,v,0)}),
                    TextureCoordinates=new PointCollection(new Point[]{new Point(0,1),new Point(1,1),new Point(1,0),new Point(0,0)}),
                    TriangleIndices=new Int32Collection(new int[]{0,1,2,0,2,3})};
            };
            pointerTimer.Tick+=delegate {CheckPointer();};
            PreviewMouseMove+=delegate(object sender,MouseEventArgs e) {
                if(e.StylusDevice!=null||!Design.Motion||ActualWidth<=0||ActualHeight<=0)return;
                Point point=e.GetPosition(this);
                Tilt(point.X/ActualWidth,point.Y/ActualHeight);
                if(activeCard==this&&!pointerTimer.IsEnabled)pointerTimer.Start();
            };
            MouseLeave+=delegate {Return();pressed=false;};
            PreviewMouseLeftButtonDown+=delegate(object sender,MouseButtonEventArgs e){down=e.GetPosition(this);pressed=true;};
            PreviewMouseLeftButtonUp+=delegate(object sender,MouseButtonEventArgs e){
                bool click=pressed && (e.GetPosition(this)-down).Length<4 && Clicked!=null;
                pressed=false;
                if(click)Invoke();
                else Return();
            };
            TouchUp+=delegate {Return();};
            TouchLeave+=delegate {Return();};
            LostTouchCapture+=delegate {Return();};
            TouchMove+=delegate(object sender,TouchEventArgs e){
                if(!Design.Motion||ActualWidth<=0||ActualHeight<=0)return;
                Point p=e.GetTouchPoint(this).Position;
                Tilt(p.X/ActualWidth,p.Y/ActualHeight);
            };
            Loaded+=delegate{
                owner=Window.GetWindow(this);
                if(owner!=null)owner.Deactivated+=OnDeactivate;
            };
            Unloaded+=delegate{
                if(owner!=null)owner.Deactivated-=OnDeactivate;
                owner=null;
                ResetEffects();
            };
            IsVisibleChanged+=delegate{if(!IsVisible)ResetEffects();};
        }
        private void OnDeactivate(object sender, EventArgs args){ResetEffects();}
        private void CheckPointer(){
            ScreenPoint cursor;
            if(owner==null||!IsVisible||!Design.Motion||!GetCursorPos(out cursor)||
               WindowFromPoint(cursor)!=new System.Windows.Interop.WindowInteropHelper(owner).Handle){
                Return();return;
            }
            CheckScreenPoint(new Point(cursor.X,cursor.Y));
        }
        internal void CheckScreenPoint(Point screen){
            Point p=PointFromScreen(screen);
            if(!new Rect(RenderSize).Contains(p) || !IsMouseOver)Return();
        }
        internal void ResetEffects(){
            pointerTimer.Stop();
            if(activeCard==this)activeCard=null;
            pressed=false;
            StopReturn();
            reflection.BeginAnimation(OpacityProperty,null);
            reflection.Opacity=0;
            reflection.Visibility=Visibility.Hidden;
            rx.Angle=ry.Angle=0;
        }
        protected override void OnKeyDown(KeyEventArgs e){if(e.OriginalSource==this&&(e.Key==Key.Enter||e.Key==Key.Space)){Invoke();e.Handled=true;}base.OnKeyDown(e);}
        internal void Tilt(double x,double y){
            if(x<0||x>1||y<0||y>1){Return();return;}
            if(activeCard!=this){
                if(activeCard!=null)activeCard.Return();
                activeCard=this;
                reflection.BeginAnimation(OpacityProperty,null);
                reflection.Visibility=Visibility.Visible;
                reflection.Opacity=1;
            }
            StopReturn();
            rx.Angle=(.5-y)*3;ry.Angle=(x-.5)*3;
            light.Center=light.GradientOrigin=new Point(x,y);
        }
        internal void Return(){
            pointerTimer.Stop();
            if(activeCard!=this)return;
            activeCard=null;
            if(!Design.Motion){ResetEffects();return;}
            double opacity=reflection.Opacity;
            reflection.Opacity=0;
            reflection.BeginAnimation(OpacityProperty,new DoubleAnimation(opacity,0,TimeSpan.FromMilliseconds(160)){
                FillBehavior=FillBehavior.Stop
            });
            initialX=rx.Angle;
            initialY=ry.Angle;
            clock.Restart();
            returning=true;
            CompositionTarget.Rendering+=Frame;
        }
        private void StopReturn(){if(returning)CompositionTarget.Rendering-=Frame;returning=false;}
        private void Frame(object sender,EventArgs args){
            double t=Math.Min(1,clock.Elapsed.TotalMilliseconds/400);
            if(t>=.4)reflection.Visibility=Visibility.Hidden;
            double p=1-Design.Spring(t);
            rx.Angle=initialX*p;ry.Angle=initialY*p;
            if(t>=1){rx.Angle=ry.Angle=0;StopReturn();}
        }
    }
}

namespace VoiceBridge {
 public sealed class VoicePreview : FrameworkElement {
  public Brush Ink {get;set;}
  readonly double[] weight={.45,.68,.9,1,.86,.65,.43};
  readonly double[] heights={4,4,4,4,4,4,4};
  readonly Stopwatch timer=Stopwatch.StartNew();
  public VoicePreview(){
   Width=32; Height=12;
   Loaded+=delegate{if(Design.Motion)CompositionTarget.Rendering+=Frame;};
   Unloaded+=delegate{CompositionTarget.Rendering-=Frame;};
  }
  void Frame(object sender, EventArgs args){if(IsVisible)InvalidateVisual();}
  protected override void OnRender(DrawingContext dc){
   double t=timer.Elapsed.TotalSeconds;
   double level=.62+.28*Math.Sin(t*3);
   for(int i=0;i<7;i++){
    double wave=Math.Sin(t*(7+i*.3)+i*1.25);
    double goal=4+24*level*weight[i]*(.63+.37*wave*wave);
    heights[i]+=(goal-heights[i])*(Design.Motion?.25:1);
    double h=Math.Max(2,heights[i]*.37);
    dc.DrawRoundedRectangle(Ink,null,new Rect(i*5,6-h/2,2,h),1,1);
   }
  }
 }
}

namespace VoiceBridge {
 public class SlidingTab:FrameworkElement {
  static readonly FrameworkPropertyMetadataOptions Render=FrameworkPropertyMetadataOptions.AffectsRender;
  static readonly DependencyProperty TopProperty=DependencyProperty.Register("TopEdge",typeof(double),typeof(SlidingTab),new FrameworkPropertyMetadata(0d,Render));
  static readonly DependencyProperty BottomProperty=DependencyProperty.Register("BottomEdge",typeof(double),typeof(SlidingTab),new FrameworkPropertyMetadata(48d,Render));
  public Brush Fill {get;set;}
  public double TopEdge {get{return (double)GetValue(TopProperty);}}
  public double BottomEdge {get{return (double)GetValue(BottomProperty);}}
  public void Move(double y){
   BeginAnimation(TopProperty,null);BeginAnimation(BottomProperty,null);
   SetValue(TopProperty,y);SetValue(BottomProperty,y+48);
  }
  public void Slide(double from,double to){
   Move(to);
   if(!Design.Motion||Math.Abs(to-from)<.1)return;
   Animate(TopProperty,from,to,to>from?78:0);
   Animate(BottomProperty,from+48,to+48,to<from?78:0);
  }
  void Animate(DependencyProperty edge,double from,double to,int delay){
   var motion=new DoubleAnimationUsingKeyFrames{FillBehavior=FillBehavior.Stop};
   motion.KeyFrames.Add(new DiscreteDoubleKeyFrame(from,KeyTime.FromTimeSpan(TimeSpan.Zero)));
   motion.KeyFrames.Add(new DiscreteDoubleKeyFrame(from,KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(delay))));
   motion.KeyFrames.Add(new EasingDoubleKeyFrame(to,KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(280+delay)),new CubicEase{EasingMode=EasingMode.EaseInOut}));
   BeginAnimation(edge,motion);
  }
  protected override void OnRender(DrawingContext dc){
   double w=ActualWidth,t=TopEdge,b=BottomEdge;
   var shape=new StreamGeometry();
   using(var g=shape.Open()){
    g.BeginFigure(new Point(w,t-16),true,true);
    g.ArcTo(new Point(w-16,t),new Size(16,16),0,false,SweepDirection.Clockwise,true,true);
    g.LineTo(new Point(12,t),true,true);
    g.ArcTo(new Point(0,t+12),new Size(12,12),0,false,SweepDirection.Counterclockwise,true,true);
    g.LineTo(new Point(0,b-12),true,true);
    g.ArcTo(new Point(12,b),new Size(12,12),0,false,SweepDirection.Counterclockwise,true,true);
    g.LineTo(new Point(w-16,b),true,true);
    g.ArcTo(new Point(w,b+16),new Size(16,16),0,false,SweepDirection.Clockwise,true,true);
   }
   dc.DrawGeometry(Fill,null,shape);
  }
 }
}
