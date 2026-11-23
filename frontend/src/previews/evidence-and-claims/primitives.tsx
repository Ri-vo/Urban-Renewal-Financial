import {useRef, useState, type ComponentPropsWithRef, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes} from 'react';

export function Button({kind='secondary',loading=false,loadingLabel='처리 중…',children,...props}:ComponentPropsWithRef<'button'>&{kind?:'primary'|'secondary';loading?:boolean;loadingLabel?:string}) {
  return <button type="button" {...props} disabled={props.disabled || loading} aria-busy={loading || undefined}
    className={`d13-ui-button d13-ui-button--${kind} ${props.className??''}`}>
    {loading && <span className="peak-spinner" aria-hidden="true" />}{loading ? loadingLabel : children}
  </button>;
}
export function Link({children,href}:{children:ReactNode;href:string}){return <a className="d13-ui-link" href={href}>{children}</a>}
export function Navigation({children,label}:{children:ReactNode;label:string}){return <nav className="d13-ui-nav" aria-label={label}>{children}</nav>}
export function Checkbox({label,...props}:InputHTMLAttributes<HTMLInputElement>&{label:string}){return <label className="d13-ui-control"><input type="checkbox" {...props}/><span>{label}</span></label>}
export function Radio({label,...props}:InputHTMLAttributes<HTMLInputElement>&{label:string}){return <label className="d13-ui-control"><input type="radio" {...props}/><span>{label}</span></label>}
export function Switch({label,...props}:InputHTMLAttributes<HTMLInputElement>&{label:string}){return <label className="d13-ui-control"><input type="checkbox" role="switch" {...props}/><span>{label}</span></label>}
export function Input({label,...props}:InputHTMLAttributes<HTMLInputElement>&{label:string}){return <label className="d13-ui-field">{label}<input {...props}/></label>}
export function Textarea({label,...props}:TextareaHTMLAttributes<HTMLTextAreaElement>&{label:string}){return <label className="d13-ui-field">{label}<textarea {...props}/></label>}
export function Select({label,children,...props}:SelectHTMLAttributes<HTMLSelectElement>&{label:string;children:ReactNode}){return <label className="d13-ui-field">{label}<select {...props}>{children}</select></label>}
export function Tabs({labels,value,onChange}:{labels:string[];value:string;onChange:(v:string)=>void}) {
  return <div className="d13-ui-tabs" role="group" aria-label="보기 선택">{labels.map(label => <Button key={label} aria-pressed={value===label} onClick={()=>onChange(label)}>{label}</Button>)}</div>;
}
export function Accordion({title,children}:{title:string;children:ReactNode}){return <details className="d13-ui-accordion"><summary>{title}</summary>{children}</details>}
export function Card({title,children}:{title:string;children:ReactNode}){return <section className="d13-ui-card"><h3>{title}</h3>{children}</section>}
export function Table({headers,rows}:{headers:string[];rows:ReactNode[][]}){return <table className="d13-ui-table"><thead><tr>{headers.map(x=><th scope="col" key={x}>{x}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i}>{row.map((cell,j)=>j===0?<th scope="row" key={j}>{cell}</th>:<td key={j}>{cell}</td>)}</tr>)}</tbody></table>}
export function Metric({label,value,detail}:{label:string;value:string;detail:string}){return <div className="d13-ui-metric"><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>}
export function Dialog({label,trigger,children}:{label:string;trigger:string;children:ReactNode}){const ref=useRef<HTMLDialogElement>(null),opener=useRef<HTMLButtonElement>(null);function close(){ref.current?.close();opener.current?.focus()}return <><Button ref={opener} onClick={()=>ref.current?.showModal()}>{trigger}</Button><dialog className="d13-ui-dialog" ref={ref} aria-label={label} onCancel={e=>{e.preventDefault();close()}}>{children}<Button onClick={close}>닫기</Button></dialog></>}
export function Popover({label,children}:{label:string;children:ReactNode}){const [open,setOpen]=useState(false);return <div className="d13-ui-popover"><Button aria-expanded={open} onClick={()=>setOpen(!open)}>{label}</Button>{open&&<div role="region" aria-label={`${label} 내용`}>{children}</div>}</div>}
export function Tooltip({label,children}:{label:string;children:ReactNode}){const [open,setOpen]=useState(false);return <span className="d13-ui-tooltip"><button type="button" aria-label={label} aria-describedby={open?'d13-tooltip-text':undefined} onFocus={()=>setOpen(true)} onBlur={()=>setOpen(false)} onMouseEnter={()=>setOpen(true)} onMouseLeave={()=>setOpen(false)}>ⓘ</button>{open&&<span id="d13-tooltip-text" role="tooltip">{children}</span>}</span>}
export function Toast({message,show}:{message:string;show:boolean}){return show?<div className="d13-ui-toast" role="status">{message}</div>:null}
