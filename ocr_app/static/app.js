const $ = id => document.getElementById(id);
let current = null;
let uploading = false;
const labels = {uploaded:'Đã tải lên',queued:'Đang chờ',running:'Đang xử lý',succeeded:'Hoàn tất',partial:'Kết quả một phần',failed:'Thất bại'};
async function api(url, options={}) {
  const response = await fetch(url, options);
  const data = await response.json();
  if(!response.ok) throw new Error(data.message || data.detail?.[0]?.msg || 'Yêu cầu không thực hiện được.');
  return data;
}
function note(message){$('notice').textContent=message;}
function option(value, text){const item=document.createElement('option');item.value=value;item.textContent=text;return item;}
async function upload(file){
  if(!file || uploading)return;
  uploading = true;
  $('form').hidden=true; current=null; note('Đang tải lên và kiểm tra tài liệu…');$('file').disabled=true;
  $('filename').textContent=file.name;
  const form=new FormData();form.append('file',file);
  try{
    current=await api('/api/jobs',{method:'POST',body:form});
    const choices={image:[['ocr_docx','Ảnh → Word (OCR)']],pdf:[['pdf_docx','PDF → Word (tự chọn trích chữ / OCR)']],docx:[['docx_pdf','Word → PDF']],xlsx:[['xlsx_docx','Excel → Word'],['xlsx_pdf','Excel → PDF']]};
    $('mode').replaceChildren(...choices[current.info.kind].map(x=>option(...x)));
    $('sheet').replaceChildren(...(current.info.sheets||[]).map(x=>option(x,x)));
    $('range').value='';$('form').hidden=false;updateOptions();note('Tài liệu hợp lệ. Chọn thiết lập rồi bắt đầu chuyển đổi.');
  }catch(error){note(error.message);}finally{uploading=false;$('file').disabled=false;loadJobs();}
}
function updateOptions(){
  $('pdf-options').hidden=current?.info.kind!=='pdf';
  $('ocr-options').hidden=!['image','pdf'].includes(current?.info.kind);
  $('excel-options').hidden=current?.info.kind!=='xlsx';
  $('print-options').hidden=$('mode').value!=='xlsx_pdf';
}
$('file').addEventListener('change',e=>upload(e.target.files[0]));
$('mode').addEventListener('change',updateOptions);
for(const event of ['dragover','dragleave','drop'])$('drop').addEventListener(event,e=>{e.preventDefault();$('drop').classList.toggle('over',event==='dragover');if(event==='drop')upload(e.dataTransfer.files[0]);});
$('form').addEventListener('submit',async event=>{
  event.preventDefault();if(!current)return;
  const options={mode:$('mode').value,language:$('language').value,psm:Number($('psm').value),sheet:$('sheet').value||null,range:$('range').value.trim()||null,paper:$('paper').value,orientation_paper:$('orientation_paper').value};
  options.layout=$('layout').value;
  for(const key of ['orientation','deskew','perspective','clahe','denoise','binarize','recalculate'])options[key]=$(key).checked;
  $('submit').disabled=true;
  try{await api(`/api/jobs/${current.task_id}/start`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(options)});note('Đã gửi tác vụ. Bạn có thể theo dõi trạng thái bên dưới.');$('form').hidden=true;current=null;loadJobs();}
  catch(error){note(error.message);}finally{$('submit').disabled=false;}
});
async function loadJobs(){
  try{
    const expanded = new Set([...$('jobs').querySelectorAll('details[open]')].map(element=>element.dataset.taskId));
    const jobs=await api('/api/jobs');$('jobs').replaceChildren();
    if(!jobs.length){const p=document.createElement('p');p.className='muted';p.textContent='Chưa có tác vụ. Bắt đầu bằng một tài liệu của bạn.';$('jobs').append(p);}
    for(const job of jobs){
      const row=document.createElement('article');row.className='job';
      const top=document.createElement('div');top.className='jobtop';
      const name=document.createElement('span');name.className='jobname';name.textContent=job.name;
      const status=document.createElement('span');status.className='badge '+job.status;status.textContent=labels[job.status]||job.status;
      top.append(name,status);
      if(['succeeded','partial'].includes(job.status)){const a=document.createElement('a');a.href=`/api/jobs/${job.task_id}/download`;a.textContent='Tải kết quả ↓';top.append(a);}
      if(!['queued','running'].includes(job.status)){const del=document.createElement('button');del.className='quiet';del.textContent='Xóa';del.setAttribute('aria-label',`Xóa tác vụ ${job.name}`);del.onclick=async()=>{try{await api(`/api/jobs/${job.task_id}`,{method:'DELETE'});if(current?.task_id===job.task_id){current=null;$('form').hidden=true;}loadJobs();}catch(e){note(e.message);}};top.append(del);}
      row.append(top);
      if(job.message){const p=document.createElement('p');p.textContent=job.message;row.append(p);}
      if(job.status==='partial'){const p=document.createElement('p');p.textContent='Một số trang/vùng chưa xử lý đầy đủ. Đối chiếu cảnh báo và nguồn trước khi sử dụng.';row.append(p);}
      for(const item of job.failed_pages||[]){const p=document.createElement('p');p.textContent=`Trang ${item.page}: ${item.error}`;row.append(p);}
      if(job.warnings?.length){const details=document.createElement('details'),summary=document.createElement('summary'),list=document.createElement('ul');details.dataset.taskId=job.task_id;details.open=expanded.has(job.task_id);summary.textContent=`${job.warnings.length} lưu ý cần kiểm tra`;for(const warning of job.warnings){const li=document.createElement('li');li.textContent=warning;list.append(li);}details.append(summary,list);row.append(details);}
      if(job.seconds!=null){const p=document.createElement('p');p.className='muted';p.textContent=`${job.seconds} giây${job.page_count?' · '+job.page_count+' trang':''} · ${new Date(job.created_at*1000).toLocaleString('vi-VN')}`;row.append(p);}
      $('jobs').append(row);
    }
  }catch(error){note(error.message);}
}
$('refresh').onclick=loadJobs;
api('/api/config').then(c=>{
  $('limits').textContent=`Tối đa ${Math.round(c.max_bytes/1048576)} MB · ${c.max_pages} trang PDF · ${c.max_cells.toLocaleString('vi-VN')} ô Excel`;
  $('retention').textContent=c.retention_hours+' giờ';
  if(c.hosted){
    document.querySelector('.local').textContent='● Xử lý trên máy chủ';
    document.querySelector('.privacy strong').textContent='Tài liệu được tải lên máy chủ để chuyển đổi.';
    document.querySelector('.intro > p:last-child').textContent='Nhận dạng tiếng Việt từ ảnh và bản scan, chuyển Word, Excel và PDF trên máy chủ.';
    const storage=document.createElement('p');storage.textContent='Hãy tải kết quả về máy. Dữ liệu có thể mất sớm khi máy chủ ngủ, khởi động lại hoặc cập nhật.';
    document.querySelector('.privacy').append(storage);
  }
  if(c.publicAccess){
    const privacy=document.createElement('p');privacy.textContent='Không cần đăng nhập. Cookie ẩn danh giúp trình duyệt này chỉ xem được tác vụ của mình. Xóa cookie hoặc đổi trình duyệt sẽ không thấy lại lịch sử cũ.';
    document.querySelector('.privacy').append(privacy);
  }
}).catch(e=>note(e.message));
loadJobs();setInterval(loadJobs,2500);
