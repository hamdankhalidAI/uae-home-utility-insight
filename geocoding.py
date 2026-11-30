"""Geocode a place name, returning candidates that require user confirmation."""
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

def lookup(place, opener=None):
    query=place.split(',')[0].strip()
    if not query or len(query)>100: raise ValueError('Enter a district or city name to look up.')
    try:
        request=Request('https://nominatim.openstreetmap.org/search?'+urlencode({'q':query,'format':'jsonv2','limit':8,'addressdetails':1,'countrycodes':'ae'}),headers={'User-Agent':'UAEHomeUtilityInsight/1.0 (local personal application)','Accept-Language':'en'})
        with (opener or urlopen)(request,timeout=15) as response: data=json.load(response)
        options=[]
        for x in data:
            a=x.get('address',{}); typ=x.get('addresstype',x.get('type',''))
            if typ in ('house','building','residential'): precision='address (unverified)'
            elif typ in ('city','town'): precision='city or town (approximate)'
            elif typ in ('county','state','administrative'): precision='administrative region (approximate; may not be a city)' 
            else: precision='district/locality (approximate)'
            options.append({'name':x.get('display_name',''),'latitude':float(x['lat']),'longitude':float(x['lon']),'precision':precision,'country_code':a.get('country_code','').upper(),'timezone':'','source':'OpenStreetMap Nominatim'})
        options.sort(key=lambda x: (0 if x['precision'].startswith('city ') else 1))
        return options
    except Exception: raise ValueError('Geocoding is unavailable. Check connectivity or enter coordinates manually.')
