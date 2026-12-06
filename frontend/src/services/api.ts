import axios from 'axios';
import { 
  MarketFeedData, 
  ScalperSetup, 
  NiftyStrategyData, 
  SMCResponse, 
  ActiveTrade, 
  ClosedTrade, 
  LedgerSummary 
} from '../types';

const api = axios.create({
  baseURL: '/api',
  timeout: 10000,
});

export const fetchMarketFeed = async (): Promise<MarketFeedData> => {
  const res = await api.get('/ticker');
  return res.data;
};

export const fetchNiftyStrategy = async (): Promise<NiftyStrategyData> => {
  const res = await api.get('/nifty');
  return res.data;
};

export const fetchScalper = async (asset: 'gold' | 'btc'): Promise<ScalperSetup> => {
  const res = await api.get(`/scalper/${asset}`);
  return res.data;
};

export const fetchSMC = async (asset: 'nifty' | 'gold' | 'btc'): Promise<SMCResponse> => {
  const res = await api.get(`/smc/${asset}`);
  return res.data;
};

export const fetchActivePositions = async (): Promise<{ active_trades: ActiveTrade[] }> => {
  const res = await api.get('/positions');
  return res.data;
};

export const executeOrder = async (order: {
  symbol: string;
  strategy_name: string;
  direction: 'LONG' | 'SHORT';
  quantity: number;
  entry_price?: number;
  sl_price?: number;
  tp_price?: number;
  option_strike?: string;
  option_type?: string;
}) => {
  const res = await api.post('/trades/execute', order);
  return res.data;
};

export const trailToBreakeven = async (tradeId: string) => {
  const res = await api.post(`/trades/trail-be/${tradeId}`);
  return res.data;
};

export const closeTrade = async (tradeId: string, exitPrice?: number) => {
  const res = await api.post(`/trades/close/${tradeId}`, { exit_price: exitPrice });
  return res.data;
};

export const fetchLedger = async (): Promise<{
  summary: LedgerSummary;
  trades: ClosedTrade[];
}> => {
  const res = await api.get('/ledger');
  return res.data;
};

export const resetLedger = async (asset?: string) => {
  const res = await api.post('/ledger/reset', null, { params: { asset } });
  return res.data;
};

export const fetchConfig = async () => {
  const res = await api.get('/config');
  return res.data;
};

export const updateConfig = async (newConfig: any) => {
  const res = await api.post('/config', newConfig);
  return res.data;
};

export default api;
