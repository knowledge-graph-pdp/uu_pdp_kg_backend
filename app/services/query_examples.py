PREFIX = '''PREFIX pdp: <https://pdp-graph.example.org/ontology#>
PREFIX d: <https://pdp-graph.example.org/data/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
'''

EXAMPLES = [
    {'id':'cq1','title':'CQ1 · Kewajiban saat insiden','description':'Norma dan tenggat yang dimodelkan pada Pasal 46.','query':PREFIX+'''SELECT ?ketentuan ?norma ?tenggat WHERE {
  d:Pasal_46 pdp:hasPart* ?ketentuan .
  ?ketentuan pdp:imposesObligation ?norma .
  OPTIONAL { ?norma pdp:hasDeadline/rdfs:label ?tenggat }
} LIMIT 100'''},
    {'id':'cq2','title':'CQ2 · Rujukan multi-hop','description':'Rujukan keluar langsung dan tidak langsung Pasal 50; edit entitas awal untuk pasal lain.','query':PREFIX+'''SELECT DISTINCT ?rujukan ?label WHERE {
  d:Pasal_50 pdp:hasPart*/pdp:refersTo+ ?rujukan .
  OPTIONAL { ?rujukan rdfs:label ?label }
} LIMIT 100'''},
    {'id':'cq3','title':'CQ3 · Kategori data','description':'Kategori umum/spesifik dan ketentuan yang secara eksplisit terhubung dalam dataset.','query':PREFIX+'''SELECT ?kategori ?label ?ketentuan WHERE {
  VALUES ?kategori { d:DataPribadiUmum d:DataPribadiSpesifik }
  ?kategori rdfs:label ?label .
  OPTIONAL { ?ketentuan pdp:concernsData ?kategori }
} LIMIT 100'''},
    {'id':'cq4','title':'CQ4 · Norma prosesor dan sanksi','description':'Norma yang terhubung ke prosesor; sanksi ditampilkan bila relasinya tersedia.','query':PREFIX+'''SELECT ?ketentuan ?norma ?sanksi WHERE {
  ?norma pdp:appliesTo d:ProsesorDataPribadi .
  ?ketentuan (pdp:imposesObligation|pdp:establishesNorm|pdp:grantsRight|pdp:imposesProhibition) ?norma .
  OPTIONAL { ?norma pdp:sanctionedBy ?sanksi }
} LIMIT 100'''},
    {'id':'cq5','title':'CQ5 · Skenario data anak','description':'Irisan norma terkait data anak beserta aktor yang sudah dimodelkan; bukan keputusan kepatuhan otomatis.','query':PREFIX+'''SELECT ?norma ?aktor ?ringkasan WHERE {
  ?norma pdp:concernsData d:DataAnak ; pdp:ringkasan ?ringkasan .
  OPTIONAL { ?norma pdp:appliesTo ?aktor }
} LIMIT 100'''}
]
