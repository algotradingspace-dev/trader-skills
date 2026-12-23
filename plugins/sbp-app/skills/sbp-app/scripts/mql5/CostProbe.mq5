// CostProbe: what a MetaTrader 5 Strategy Tester really charges per symbol, so the builder's Symbol Settings can be
// set to the same costs (sbp-app skill, references/builder-vs-metatrader.md). Prints each symbol's swap specification,
// then every Tuesday at OpenHour opens Lots long and short on each symbol (hedging account; on a netting account long
// and short alternate weeks), closes them on Wednesday at OpenHour (one rollover) and prints every deal's commission
// and swap plus the notional at entry in the account currency. Lines start with "CP|"; cost_probe_read.py reads them
// from the tester's agent log. Run it in the Strategy Tester on Open prices only, H1, a few weeks, with a deposit
// large enough for 1 lot on every symbol. Keep the Symbols input under about 250 characters: MetaTrader cuts a
// longer string input; split long lists into several runs.
#property strict
#include <Trade\Trade.mqh>

input string Symbols  = "EURUSD";   // comma separated
input double Lots     = 1.0;
input int    OpenHour = 10;
input bool   ListAll  = true;       // print every symbol the server has (name, path, profit currency)

string syms[];
int    nsym = 0;
int    lastOpen = -1, lastClose = -1, week = 0;
bool   hedging = true;
CTrade tr;

double Notional(const string s, double price)
  {
   double p = 0;
   if(!OrderCalcProfit(ORDER_TYPE_BUY, s, Lots, price, price * 1.01, p)) return -1;
   return p * 100.0;   // profit of a 1 % move x 100 = notional of Lots in the account currency
  }

int OnInit()
  {
   hedging = (AccountInfoInteger(ACCOUNT_MARGIN_MODE) == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING);
   PrintFormat("CP|ACCOUNT|%s|%s|%d", AccountInfoString(ACCOUNT_CURRENCY), hedging ? "hedging" : "netting",
               (int)AccountInfoInteger(ACCOUNT_LEVERAGE));
   if(ListAll)
     {
      int tot = SymbolsTotal(false);
      for(int i = 0; i < tot; i++)
        {
         string s = SymbolName(i, false);
         PrintFormat("CP|SYM|%s|%s|%s", s, SymbolInfoString(s, SYMBOL_PATH), SymbolInfoString(s, SYMBOL_CURRENCY_PROFIT));
        }
     }
   string raw[];
   int k = StringSplit(Symbols, ',', raw);
   ArrayResize(syms, k);
   for(int i = 0; i < k; i++)
     {
      string s = raw[i];
      StringTrimLeft(s); StringTrimRight(s);
      if(s == "") continue;
      if(!SymbolSelect(s, true)) { PrintFormat("CP|MISSING|%s", s); continue; }
      syms[nsym++] = s;
      PrintFormat("CP|SPEC|%s|%d|%.5f|%.5f|%d|%.2f|%.8f|%.8f|%d|%s|%s|%d|%.2f",
                  s, (int)SymbolInfoInteger(s, SYMBOL_SWAP_MODE), SymbolInfoDouble(s, SYMBOL_SWAP_LONG),
                  SymbolInfoDouble(s, SYMBOL_SWAP_SHORT), (int)SymbolInfoInteger(s, SYMBOL_SWAP_ROLLOVER3DAYS),
                  SymbolInfoDouble(s, SYMBOL_TRADE_CONTRACT_SIZE), SymbolInfoDouble(s, SYMBOL_TRADE_TICK_SIZE),
                  SymbolInfoDouble(s, SYMBOL_POINT), (int)SymbolInfoInteger(s, SYMBOL_DIGITS),
                  SymbolInfoString(s, SYMBOL_CURRENCY_PROFIT), SymbolInfoString(s, SYMBOL_CURRENCY_MARGIN),
                  (int)SymbolInfoInteger(s, SYMBOL_TRADE_CALC_MODE), SymbolInfoDouble(s, SYMBOL_VOLUME_MIN));
     }
   ArrayResize(syms, nsym);
   return INIT_SUCCEEDED;
  }

void OnTick()
  {
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   if(dt.day_of_week == 2 && dt.hour >= OpenHour && lastOpen != dt.day_of_year)
     {
      lastOpen = dt.day_of_year; week++;
      for(int i = 0; i < nsym; i++)
        {
         string s = syms[i];
         MqlTick t;
         if(!SymbolInfoTick(s, t) || t.ask <= 0) { PrintFormat("CP|NOTICK|%s|%s", s, TimeToString(TimeCurrent())); continue; }
         bool doBuy = hedging || (week % 2 == 1), doSell = hedging || (week % 2 == 0);
         if(doBuy  && tr.Buy(Lots, s))  PrintFormat("CP|OPEN|%s|buy|%s|%.6f|%.2f|%.6f",  s, TimeToString(TimeCurrent()), t.ask, Notional(s, t.ask), t.ask - t.bid);
         if(doSell && tr.Sell(Lots, s)) PrintFormat("CP|OPEN|%s|sell|%s|%.6f|%.2f|%.6f", s, TimeToString(TimeCurrent()), t.bid, Notional(s, t.bid), t.ask - t.bid);
        }
     }
   if(dt.day_of_week == 3 && dt.hour >= OpenHour && lastClose != dt.day_of_year)
     {
      lastClose = dt.day_of_year;
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong tk = PositionGetTicket(i);
         if(tk > 0) tr.PositionClose(tk);
        }
     }
  }

void OnDeinit(const int reason)
  {
   HistorySelect(0, TimeCurrent() + 86400);
   int n = HistoryDealsTotal();
   for(int i = 0; i < n; i++)
     {
      ulong d = HistoryDealGetTicket(i);
      if(d == 0) continue;
      PrintFormat("CP|DEAL|%s|%s|%d|%d|%.2f|%.6f|%.2f|%.2f|%.2f|%.2f", HistoryDealGetString(d, DEAL_SYMBOL),
                  TimeToString((datetime)HistoryDealGetInteger(d, DEAL_TIME)), (int)HistoryDealGetInteger(d, DEAL_TYPE),
                  (int)HistoryDealGetInteger(d, DEAL_ENTRY), HistoryDealGetDouble(d, DEAL_VOLUME),
                  HistoryDealGetDouble(d, DEAL_PRICE), HistoryDealGetDouble(d, DEAL_COMMISSION),
                  HistoryDealGetDouble(d, DEAL_SWAP), HistoryDealGetDouble(d, DEAL_PROFIT), HistoryDealGetDouble(d, DEAL_FEE));
     }
   Print("CP|END");
  }
