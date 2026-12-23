//+------------------------------------------------------------------+
//| SQXSpreadStats.mq5 - trades nothing. Run it in the tester on     |
//| real ticks: for every H1 hour (server time) it writes the spread  |
//| of the first tick (what a bar-open market order pays), the       |
//| tick-weighted mean, min, max and the tick count, in points, to   |
//| Common\Files\<Prefix>_<symbol>.csv. Lab script (sqx-app),         |
//| measures the broker's real spread against the fixed |
//| spread typed into StrategyQuant X.                                |
//+------------------------------------------------------------------+
#property strict
#property description "Writes the real spread per server hour (first tick, mean, min, max, ticks). Trades nothing."

input string Prefix = "SQXSPR";

int      fh = INVALID_HANDLE;
datetime curHour = 0;
long     nTicks = 0;
double   sumSp = 0;
int      firstSp = 0, minSp = 0, maxSp = 0;

int OnInit()
  {
   fh = FileOpen(Prefix + "_" + _Symbol + ".csv", FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(fh == INVALID_HANDLE)
     {
      Print("SQXSpreadStats: cannot open file, error ", GetLastError());
      return(INIT_FAILED);
     }
   FileWrite(fh, "hour", "first", "mean", "min", "max", "ticks");
   return(INIT_SUCCEEDED);
  }

void FlushHour()
  {
   if(curHour == 0 || nTicks == 0)
      return;
   FileWrite(fh, TimeToString(curHour, TIME_DATE | TIME_MINUTES), firstSp,
             DoubleToString(sumSp / (double)nTicks, 2), minSp, maxSp, nTicks);
  }

void OnTick()
  {
   MqlTick t;
   if(!SymbolInfoTick(_Symbol, t) || t.bid <= 0 || t.ask <= 0)
      return;
   int sp = (int)MathRound((t.ask - t.bid) / _Point);
   datetime h = t.time - (t.time % 3600);
   if(h != curHour)
     {
      FlushHour();
      curHour = h;
      nTicks = 0;
      sumSp = 0;
      firstSp = sp;
      minSp = sp;
      maxSp = sp;
     }
   nTicks++;
   sumSp += sp;
   if(sp < minSp) minSp = sp;
   if(sp > maxSp) maxSp = sp;
  }

void OnDeinit(const int reason)
  {
   FlushHour();
   if(fh != INVALID_HANDLE)
      FileClose(fh);
   Print("SQXSpreadStats: done");
  }
