import React from 'react';
import { 
  BarChart3, 
  Coins, 
  Zap, 
  Compass, 
  FileSpreadsheet, 
  Settings, 
  SlidersHorizontal 
} from 'lucide-react';

export type DeskId = 'nifty' | 'gold' | 'btc' | 'smc' | 'ledger';

interface SidebarProps {
  activeDesk: DeskId;
  onSelectDesk: (desk: DeskId) => void;
  openSettingsModal?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeDesk,
  onSelectDesk,
}) => {
  const navItems = [
    {
      id: 'nifty' as DeskId,
      name: 'NIFTY 50 Options',
      badge: 'NSE 65 LOT',
      badgeColor: 'text-emerald-400 bg-emerald-950/60 border-emerald-800/60',
      icon: BarChart3,
      desc: 'CPR • 15m ORB • Box Fade'
    },
    {
      id: 'gold' as DeskId,
      name: 'Gold Micro-Scalper',
      badge: 'XAUUSD $2 SL',
      badgeColor: 'text-amber-400 bg-amber-950/60 border-amber-800/60',
      icon: Coins,
      desc: 'BB(20,2) • Donchian • BE Ratchet'
    },
    {
      id: 'btc' as DeskId,
      name: 'Bitcoin Scalper',
      badge: '24/7 $150 SL',
      badgeColor: 'text-orange-400 bg-orange-950/60 border-orange-800/60',
      icon: Zap,
      desc: 'Fast RSI(7) • VWAP Bands'
    },
    {
      id: 'smc' as DeskId,
      name: 'SMC Radar',
      badge: 'INSTITUTIONAL',
      badgeColor: 'text-purple-400 bg-purple-950/60 border-purple-800/60',
      icon: Compass,
      desc: 'Order Blocks • FVG • Liquidity'
    },
    {
      id: 'ledger' as DeskId,
      name: 'Trade Ledger & P&L',
      badge: 'ZERODHA TAX',
      badgeColor: 'text-blue-400 bg-blue-950/60 border-blue-800/60',
      icon: FileSpreadsheet,
      desc: 'STT • Brokerage • Analytics'
    },
  ];

  return (
    <aside className="w-64 border-r border-dark-700/80 bg-dark-900/95 flex flex-col justify-between shrink-0 select-none">
      <div className="p-3 space-y-1">
        <div className="px-3 py-2 text-[10px] font-mono font-bold uppercase tracking-wider text-slate-400">
          Trading Workspaces
        </div>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeDesk === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelectDesk(item.id)}
              className={`w-full text-left p-3 rounded-xl transition-all border flex flex-col space-y-1 group ${
                isActive
                  ? 'bg-dark-800/90 border-trade-accent/50 text-white shadow-lg shadow-blue-500/5'
                  : 'bg-transparent border-transparent text-slate-400 hover:bg-dark-850 hover:text-slate-200'
              }`}
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-2.5">
                  <Icon className={`w-4 h-4 ${isActive ? 'text-trade-accent' : 'text-slate-400 group-hover:text-slate-200'}`} />
                  <span className="font-semibold text-xs tracking-wide">{item.name}</span>
                </div>
                <span className={`text-[9px] font-mono font-bold px-1.5 py-0.5 rounded border ${item.badgeColor}`}>
                  {item.badge}
                </span>
              </div>
              <p className="text-[11px] text-slate-400 font-mono pl-6 truncate">
                {item.desc}
              </p>
            </button>
          );
        })}
      </div>

      {/* Footer Info Box */}
      <div className="p-3 border-t border-dark-700/60 bg-dark-950/50">
        <div className="rounded-lg p-2.5 bg-dark-850/80 border border-dark-700/80 space-y-1.5">
          <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
            <span>Risk Model</span>
            <span className="text-emerald-400 font-semibold">Strict 1:2 R:R</span>
          </div>
          <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
            <span>NIFTY Lot</span>
            <span className="text-slate-200 font-semibold">65 Units</span>
          </div>
          <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
            <span>Stop Rules</span>
            <span className="text-amber-400 font-semibold">Auto-Breakeven</span>
          </div>
        </div>
      </div>
    </aside>
  );
};
