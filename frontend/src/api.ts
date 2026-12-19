export const API_BASE = (import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? 'http://localhost:8000' : '')).replace(/\/$/, '');

export type Surah = { id:number; name_ar:string; name_translit:string; name_meaning:string; revelation:'meccan'|'medinan'|string; ayah_count:number; bismillah_pre:boolean; juz_start:number; page_start:number; page_end:number };
export type Ayah = { id:number; surah:number; ayah:number; ref:string; juz:number; page:number; ruku:number; manzil:number; hizb_quarter:number; sajda:string|null; text:string; transliteration?:string|null; translations?:Record<string,string|null>; audio?:string|null; matched_in?:string[] };
export type Sources = Record<string,{name?:string;author?:string;language?:string;direction?:string;origin?:string;script?:string}>;
export type SurahResponse = {surah:Surah;range:{from:number;to:number};ayahs:Ayah[];prev_surah:number|null;next_surah:number|null;sources:Sources};
export type AyahResponse = {ayah:Ayah;surah:Surah;prev:string|null;next:string|null;sources:Sources};
export type SearchResponse = {query:string;reference:Ayah|null;surahs:Surah[];total:number;limit:number;offset:number;results:Ayah[];sources:Sources};
export type Reciter = {key:string;name:string;kind:string;language:string;has_ayah_audio:boolean;has_surah_audio:boolean};

const etags = new Map<string,string>();
const cache = new Map<string,unknown>();
async function request<T>(path:string, init?:RequestInit):Promise<T>{
  const url = `${API_BASE}${path}`;
  const headers = new Headers(init?.headers);
  const tag = etags.get(url); if(tag) headers.set('If-None-Match',tag);
  const response = await fetch(url,{...init,headers});
  if(response.status===304 && cache.has(url)) return cache.get(url) as T;
  const nextTag=response.headers.get('ETag'); if(nextTag) etags.set(url,nextTag);
  const body=await response.json().catch(()=>({error:'The server returned an unreadable response.'}));
  if(!response.ok) throw new Error(typeof body?.error==='string'?body.error:`Request failed (${response.status})`);
  cache.set(url,body); return body as T;
}
function query(params:Record<string,string|number|boolean|undefined>){const q=new URLSearchParams();Object.entries(params).forEach(([k,v])=>{if(v!==undefined)q.set(k,String(v))});return q.toString()}
const display=(translation='ur-jalandhry',script='uthmani')=>({translations:`${translation},en-sahih`,transliteration:true,script});
export const api={
  info:()=>request<{version:string;data_version:string;translations:unknown[];reciters:Reciter[];notice:string}>('/api/info'),
  surahs:()=>request<{surahs:Surah[]}>('/api/surahs'),
  surah:(n:number,from?:number,to?:number,reciter?:string,translation='ur-jalandhry',script='uthmani')=>request<SurahResponse>(`/api/surahs/${n}?${query({...display(translation,script),from,to,reciter})}`),
  ayah:(ref:string,reciter?:string,translation='ur-jalandhry',script='uthmani')=>request<AyahResponse>(`/api/ayah/${encodeURIComponent(ref)}?${query({...display(translation,script),reciter})}`),
  ayahOfDay:(translation='ur-jalandhry',script='uthmani')=>request<{date:string;ayah:Ayah;surah:Surah;sources:Sources}>(`/api/ayah-of-the-day?${query({...display(translation,script),tz:'Asia/Karachi'})}`),
  search:(q:string,offset=0,translation='ur-jalandhry',script='uthmani')=>request<SearchResponse>(`/api/search?${query({q,offset,limit:10,...display(translation,script)})}`),
  reciters:()=>request<{reciters:Reciter[]}>('/api/reciters'),
  audioAyah:(reciter:string,surah:number,ayah:number)=>`${API_BASE}/api/audio/${reciter}/${surah}/${ayah}`,
  audioSurah:(reciter:string,surah:number)=>`${API_BASE}/api/audio/${reciter}/${surah}`,
};
