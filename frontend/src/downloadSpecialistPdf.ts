import {jsPDF} from 'jspdf';

// Render the visible report, so downloaded content matches the reviewed snapshot.
export async function downloadSpecialistPdf(report: HTMLElement) {
  const pdf = new jsPDF({unit:'mm',format:'a4'});
  const margin=16, width=178, bottom=278;
  let y=18;
  function line(text:string,size=10,bold=false) {
    pdf.setFont('helvetica',bold?'bold':'normal');
    pdf.setFontSize(size);
    pdf.setTextColor(36,62,50);
    const lines=pdf.splitTextToSize(text,width) as string[];
    const height=size*0.45;
    for (const part of lines) {
      if(y+height>bottom){pdf.addPage();y=18;}
      pdf.text(part,margin,y);y+=height;
    }
    y+=2;
  }
  function walk(element:Element) {
    const tag=element.tagName.toLowerCase();
    if(['h1','h2','h3'].includes(tag)) {
      if(y>bottom-25){pdf.addPage();y=18;}
      y+=3;line(element.textContent||'',tag==='h1'?19:tag==='h2'?14:11,true);return;
    }
    if(tag==='dl') {
      for(const field of Array.from(element.children)) {
        const label=field.querySelector('dt')?.textContent||'';
        const value=field.querySelector('dd')?.textContent||'';
        line(label+': '+value);
      }
      return;
    }
    if(tag==='p'||tag==='li'){line((tag==='li'?'? ':'')+(element.textContent||''));return;}
    for(const child of Array.from(element.children))walk(child);
  }
  walk(report);
  const total=pdf.getNumberOfPages();
  for(let page=1;page<=total;page++){
    pdf.setPage(page);pdf.setFont('helvetica','normal');pdf.setFontSize(8);pdf.setTextColor(100);
    pdf.text('Smart Sleep Sentinel',margin,288);
    pdf.text(`Page ${page} of ${total}`,194,288,{align:'right'});
  }
  pdf.setProperties({title:'Sleep specialist consultation report',author:'Smart Sleep Sentinel'});
  const date=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Manila',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  pdf.save(`Smart_Sleep_Sentinel_Specialist_Report_${date}.pdf`);
}
