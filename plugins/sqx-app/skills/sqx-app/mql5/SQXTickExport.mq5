//+------------------------------------------------------------------+
//| SQXTickExport: write every tick the tester plays (model 4, real   |
//| ticks) to Common\Files\<Prefix>_<symbol>_TICK.csv in the layout   |
//| SQX's tick import recognises with format=auto (SQX build 145)      |
//|   header line (skipped), then                                     |
//|   yyyy.MM.dd HH:mm:ss.SSS,Ask,Bid,Volume   (server time, ASK      |
//|   FIRST; Volume = 1 when the broker sends none)                   |
//| SQX's own export layout (yyyyMMdd ...,Bid,Ask) is NOT recognised. |
//| Import: sqcli -data action=import symbol=<X> instrument=<X>       |
//|   filepath=<csv> format=auto timeframe=TICK timezone=UTC          |
//| Run it as a Strategy Tester test (any period, real ticks) over    |
//| the window wanted; it trades nothing. About 45 bytes a tick:      |
//| a major pair has 40-70 M ticks a year. Part of the sqx-app skill. |
//+------------------------------------------------------------------+
#property strict
input string Prefix = "MT5T";

int h = INVALID_HANDLE;
long n = 0;
long lastMsc = 0;
double lastBid = 0, lastAsk = 0;

string Pad(long v, int w) { string s = IntegerToString(v); while(StringLen(s) < w) s = "0" + s; return s; }

int OnInit()
{
   string fn = Prefix + "_" + _Symbol + "_TICK.csv";
   h = FileOpen(fn, FILE_WRITE | FILE_ANSI | FILE_TXT | FILE_COMMON);
   if(h == INVALID_HANDLE) { Print("SQXTickExport: cannot open ", fn, ", error ", GetLastError()); return(INIT_FAILED); }
   FileWriteString(h, "DateTime,Ask,Bid,Volume\r\n");
   return(INIT_SUCCEEDED);
}

void OnTick()
{
   MqlTick t;
   if(!SymbolInfoTick(_Symbol, t)) return;
   if(t.bid <= 0 || t.ask <= 0) return;
   if(t.time_msc == lastMsc && t.bid == lastBid && t.ask == lastAsk) return;   // same tick delivered twice
   lastMsc = t.time_msc; lastBid = t.bid; lastAsk = t.ask;
   MqlDateTime d; TimeToStruct(t.time, d);
   long vol = (long)t.volume; if(vol <= 0) vol = 1;
   FileWriteString(h, Pad(d.year, 4) + "." + Pad(d.mon, 2) + "." + Pad(d.day, 2) + " " + Pad(d.hour, 2) + ":" + Pad(d.min, 2) + ":"
                   + Pad(d.sec, 2) + "." + Pad(t.time_msc % 1000, 3) + "," + DoubleToString(t.ask, _Digits) + ","
                   + DoubleToString(t.bid, _Digits) + "," + IntegerToString(vol) + "\r\n");
   n++;
}

void OnDeinit(const int reason)
{
   if(h != INVALID_HANDLE) FileClose(h);
   PrintFormat("SQXTickExport: %I64d ticks of %s written to Common\\Files\\%s_%s_TICK.csv", n, _Symbol, Prefix, _Symbol);
}
