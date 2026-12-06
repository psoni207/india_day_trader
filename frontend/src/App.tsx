import React, { useState, useEffect } from 'react';
import { Header } from './components/Header';
import { Sidebar, DeskId } from './components/Sidebar';
import { NiftyDesk } from './views/NiftyDesk';
import { GoldDesk } from './views/GoldDesk';
import { CryptoDesk } from './views/CryptoDesk';
import { SmcDesk } from './views/SmcDesk';
import { LedgerDesk } from './views/LedgerDesk';
import { ActivePositionsDrawer } from './components/ActivePositionsDrawer';
import { OrderExecutionModal } from './components/OrderExecutionModal';
import { MarketFeedData, ActiveTrade } from './types';
import { fetchMarketFeed, fetchActivePositions } from './services/api';
import { wsClient } from './services/websocket';

export const App: React.FC = () => {
  const [activeDesk, setActiveDesk] = useState<DeskId>('nifty');
  const [marketFeed, setMarketFeed] = useState<MarketFeedData | null>(null);
  const [activeTrades, setActiveTrades] = useState<ActiveTrade[]>([]);
  const [isPositionsDrawerOpen, setIsPositionsDrawerOpen] = useState<boolean>(false);
  const [orderModalData, setOrderModalData] = useState<any | null>(null);
  const [isConnected, setIsConnected] = useState<boolean>(false);

  // Load active positions & market ticker
  const refreshPositions = async () => {
    try {
      const res = await fetchActivePositions();
      setActiveTrades(res.active_trades || []);
    } catch (e) {
      console.error("Failed to load positions:", e);
    }
  };

  const refreshMarketFeed = async () => {
    try {
      const data = await fetchMarketFeed();
      setMarketFeed(data);
    } catch (e) {
      console.error("Failed to load market feed:", e);
    }
  };

  useEffect(() => {
    refreshPositions();
    refreshMarketFeed();

    // Setup periodic polling backup
    const posTimer = setInterval(refreshPositions, 2000);
    const feedTimer = setInterval(refreshMarketFeed, 4000);

    // Setup WebSocket live subscription
    const unsubscribe = wsClient.subscribe((data) => {
      setIsConnected(true);
      if (data.type === 'TICK' && data.data) {
        setMarketFeed(data.data);
      }
    });

    return () => {
      clearInterval(posTimer);
      clearInterval(feedTimer);
      unsubscribe();
    };
  }, []);

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-dark-950 text-slate-100 font-sans">
      {/* Top Header */}
      <Header
        marketFeed={marketFeed}
        activeTrades={activeTrades}
        isConnected={isConnected}
        onOpenPositionsDrawer={() => setIsPositionsDrawerOpen(true)}
      />

      {/* Main Workspace Body */}
      <div className="flex flex-1 overflow-hidden">
        {/* Sidebar Navigation */}
        <Sidebar
          activeDesk={activeDesk}
          onSelectDesk={setActiveDesk}
        />

        {/* Dynamic Desk Workspace View */}
        <main className="flex-1 flex flex-col overflow-hidden bg-dark-950">
          {activeDesk === 'nifty' && (
            <NiftyDesk onOpenOrderModal={(data) => setOrderModalData(data)} />
          )}
          {activeDesk === 'gold' && (
            <GoldDesk onOpenOrderModal={(data) => setOrderModalData(data)} />
          )}
          {activeDesk === 'btc' && (
            <CryptoDesk onOpenOrderModal={(data) => setOrderModalData(data)} />
          )}
          {activeDesk === 'smc' && (
            <SmcDesk onOpenOrderModal={(data) => setOrderModalData(data)} />
          )}
          {activeDesk === 'ledger' && (
            <LedgerDesk />
          )}
        </main>
      </div>

      {/* Active Positions Drawer */}
      <ActivePositionsDrawer
        isOpen={isPositionsDrawerOpen}
        onClose={() => setIsPositionsDrawerOpen(false)}
        trades={activeTrades}
        onRefresh={refreshPositions}
      />

      {/* Fast Order Execution Modal */}
      <OrderExecutionModal
        isOpen={!!orderModalData}
        onClose={() => setOrderModalData(null)}
        defaultData={orderModalData}
        onOrderExecuted={() => {
          refreshPositions();
          setIsPositionsDrawerOpen(true);
        }}
      />
    </div>
  );
};

export default App;
