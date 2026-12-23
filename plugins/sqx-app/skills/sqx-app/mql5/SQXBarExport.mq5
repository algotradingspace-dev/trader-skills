//+------------------------------------------------------------------+
//| SQXBarExport: write the tester's own M1 history of the test       |
//| symbol to Common\Files\<Prefix>_<symbol>.csv when the test ends,  |
//| in the format SQX's "-data action=import" reads:                  |
//|   yyyy.MM.dd,HH:mm,open,high,low,close,tickvolume                 |
//| and <Prefix>_<symbol>_spread.csv: yyyy.MM.dd,HH:mm,spread(points) |
//| Run it as a Strategy Tester test (H1) over the window wanted,     |
//| model 1 (1-minute OHLC) or 4 (real ticks): on Open prices (2) MT5 |
//| refuses M1 requests and the files stay empty. It    |
//| trades nothing. Part of the sqx-app skill.                       |
//+------------------------------------------------------------------+
#property strict
input datetime ExportFrom = D'2017.01.01';
input string   Prefix     = "MT5M1";

int OnInit() { return(INIT_SUCCEEDED); }
void OnTick() {}

void OnDeinit(const int reason)
{
   string fn = Prefix + "_" + _Symbol + ".csv";
   string fs = Prefix + "_" + _Symbol + "_spread.csv";
   int h = FileOpen(fn, FILE_WRITE | FILE_ANSI | FILE_TXT | FILE_COMMON);
   int hs = FileOpen(fs, FILE_WRITE | FILE_ANSI | FILE_TXT | FILE_COMMON);
   if(h == INVALID_HANDLE || hs == INVALID_HANDLE) { Print("SQXBarExport: cannot open files, error ", GetLastError()); return; }
   datetime tend = TimeCurrent();
   long n = 0; int errs = 0;
   MqlRates r[];
   for(datetime a = ExportFrom; a < tend; a += 7 * 86400)
   {
      datetime b = a + 7 * 86400 - 1;
      if(b > tend) b = tend;
      int k = CopyRates(_Symbol, PERIOD_M1, a, b, r);
      if(k < 0) { errs++; if(errs == 1) Print("SQXBarExport: CopyRates M1 failed, error ", GetLastError(), " (Open prices model refuses M1: use 1-minute OHLC)"); continue; }
      for(int i = 0; i < k; i++)
      {
         string d = TimeToString(r[i].time, TIME_DATE) + "," + TimeToString(r[i].time, TIME_MINUTES);
         FileWriteString(h, d + "," + DoubleToString(r[i].open, _Digits) + "," + DoubleToString(r[i].high, _Digits) + ","
                         + DoubleToString(r[i].low, _Digits) + "," + DoubleToString(r[i].close, _Digits) + ","
                         + IntegerToString(r[i].tick_volume) + "\r\n");
         FileWriteString(hs, d + "," + IntegerToString(r[i].spread) + "\r\n");
         n++;
      }
   }
   FileClose(h);
   FileClose(hs);
   if(n == 0) Print("SQXBarExport: FAILED, no M1 bars written (", errs, " failed requests)");
   PrintFormat("SQXBarExport: %I64d M1 bars of %s from %s to %s written to Common\\Files\\%s",
               n, _Symbol, TimeToString(ExportFrom), TimeToString(tend), fn);
}
