"use strict";
const $ = (id) => document.getElementById(id);
const formatMoney = (cents) => cents === undefined ? "—" : "S/ " + (cents / 100).toLocaleString("en-US", {minimumFractionDigits:2,maximumFractionDigits:2});
const statuses = {approved:"Válida",review:"Revisión",duplicate:"Duplicada",rejected:"Rechazada"};
const sampleNames = {valida:"factura-valida.pdf",escaneada:"factura-escaneada.pdf",revision:"factura-revision.pdf",duplicada:"factura-duplicada.pdf"};
let chosen = null, latestEvents = [], busy = false;
const create = (tag, value, className) => {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
};
function error(message){
  $("server-error").hidden = !message;
  $("server-error").textContent = message || "";
}
async function json(url, options){
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "No se pudo completar la solicitud.");
  return data;
}
function setBusy(value){
  busy = value;
  $("submit").disabled = value || !chosen;
  $("browse").disabled = value;
  document.querySelectorAll("[data-sample]").forEach(button => button.disabled = value);
}
function setChosen(file){
  if (busy) return;
  error("");
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".pdf") || file.size === 0 || file.size > 8*1024*1024){
    error("Selecciona un PDF válido, de hasta 8 MB.");
    chosen = null;
    $("file-label").textContent = "Arrastra tu factura aquí";
    $("file-desc").textContent = "PDF de hasta 4 páginas";
  } else {
    chosen = file;
    $("file-label").textContent = chosen.name;
    $("file-desc").textContent = Math.ceil(chosen.size / 1024) + " KB · Listo para analizar";
  }
  setBusy(false);
}
function toBase64(buffer){
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for(let i=0;i<bytes.length;i+=8192) binary += String.fromCharCode(...bytes.subarray(i,i+8192));
  return btoa(binary);
}
function result(event){
  $("empty-result").hidden = true;
  $("result-content").hidden = false;
  $("result-method").textContent = event.method || "Sin extracción";
  const pill = $("result-status");
  pill.textContent = statuses[event.status] || event.status;
  pill.className = "pill " + event.status;
  $("result-reference").textContent = "Evento #" + (event.event_id || event.id);
  const fields = $("result-fields");
  fields.replaceChildren();
  const labels = [["Emisor","supplier"],["RUC","tax_id"],["Factura","number"],["Fecha","date"],["Subtotal","subtotal"],["IGV","tax"],["Total","total"]];
  for (const [label,key] of labels){
    const group = create("div");
    group.append(create("dt",label),create("dd",["subtotal","tax","total"].includes(key) ? formatMoney(event.fields[key]) : (event.fields[key] || "No extraído")));
    fields.append(group);
  }
  const issues = $("result-issues");
  issues.replaceChildren();
  if(event.issues.length){
    const box=create("div",undefined,"notice " + (event.status==="rejected"?"error":"warn"));
    box.append(create("strong", event.status==="duplicate"?"Duplicado identificado":"Alertas de validación"));
    const ul=create("ul");
    event.issues.forEach(issue=>ul.append(create("li",issue)));
    box.append(ul); issues.append(box);
  } else {
    issues.append(create("div","Factura registrada con éxito. No se detectaron inconsistencias.","notice"));
  }
}
function table(){
  const rows=$("history-rows");
  rows.replaceChildren();
  const filter=$("status-filter").value;
  let count=0;
  for(const event of latestEvents){
    if(filter && event.status!==filter) continue;
    count++;
    const tr=create("tr");
    const name=create("td");
    const link=create("button",event.filename,"row-link");
    link.type="button";link.addEventListener("click",()=>result(event));
    name.append(link,create("small","Evento #"+event.id));
    const doc=create("td");
    doc.append(create("strong",event.fields.number||"—"),create("small",event.fields.tax_id||"RUC no extraído"));
    const status=create("td");status.append(create("span",statuses[event.status],"pill "+event.status));
    const date = new Date(event.created_at);
    tr.append(name,doc,create("td",event.method||"—"),create("td",formatMoney(event.fields.total)),status,create("td",date.toLocaleString("es-PE",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"})));
    tr.addEventListener("click",()=>result(event));
    rows.append(tr);
  }
  if(!count){
    const tr=create("tr"), td=create("td","Sin eventos en este filtro.","empty-table");
    td.colSpan=6;tr.append(td);rows.append(tr);
  }
}
async function refresh(){
  const data=await json("/api/dashboard");
  latestEvents=data.events;
  $("metric-invoices").textContent=data.summary.invoices;
  $("metric-total").textContent=formatMoney(data.summary.total_cents);
  $("metric-review").textContent=data.summary.review;
  $("metric-duplicate").textContent=data.summary.duplicate;
  table();
}
async function processFile(file){
  if(busy) return;
  error("");setBusy(true);
  $("progress").textContent="Analizando " + file.name + "… El OCR puede tardar unos segundos.";
  try {
    const encoded=toBase64(await file.arrayBuffer());
    const event=await json("/api/invoices",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({filename:file.name,pdf_base64:encoded})});
    result(event);await refresh();
    $("progress").textContent="Procesamiento finalizado: " + statuses[event.status] + ".";
  } catch(e){error(e.message);$("progress").textContent="No se pudo completar el procesamiento.";}
  finally{setBusy(false);}
}
$("browse").addEventListener("click",()=>$("file").click());
$("file").addEventListener("change",()=>setChosen($("file").files[0]));
$("drop-area").addEventListener("dragover",e=>{e.preventDefault();$("drop-area").classList.add("drag");});
$("drop-area").addEventListener("dragleave",()=>$("drop-area").classList.remove("drag"));
$("drop-area").addEventListener("drop",e=>{e.preventDefault();$("drop-area").classList.remove("drag");setChosen(e.dataTransfer.files[0]);});
$("submit").addEventListener("click",()=>{if(chosen)processFile(chosen);});
document.querySelectorAll("[data-sample]").forEach(button=>button.addEventListener("click",async()=>{
  if(busy || !sampleNames[button.dataset.sample])return;
  try{
    const res=await fetch("/samples/"+button.dataset.sample);
    if(!res.ok)throw new Error("No se pudo abrir el ejemplo.");
    const file=new File([await res.blob()],sampleNames[button.dataset.sample],{type:"application/pdf"});
    setChosen(file);await processFile(file);
  }catch(e){error(e.message);}
}));
$("status-filter").addEventListener("change",table);
refresh().catch(e=>error(e.message));
