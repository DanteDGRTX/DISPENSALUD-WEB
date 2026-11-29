// Same-account MVC fragments. Preserve live form DOM until deliberate replacement.
export class SpringWorkspace {
  constructor(auth, uid, onUpdated=()=>{}) {
    this.auth=auth; this.uid=uid; this.onUpdated=onUpdated; this.active=true;
    this.busy=false; this.dirty=false; this.root=null; this.controller=null;
    this.html=''; this.loaded=0; this.generation=0;this.intentVersion=0;
  }
  check() {
    if(!this.active || this.auth.currentUser?.uid!==this.uid || !this.auth.currentUser?.emailVerified)
      throw Error('La sesión cambió. Vuelve a ingresar.');
  }
  cancel(){this.generation++;this.controller?.abort();this.busy=false;}
  close(){this.cancel();this.active=false;this.html='';this.root?.replaceChildren?.();this.root=null;this.dirty=false;}
  mount(root){
    if(!root || !this.active || this.root===root)return;
    const previous=this.root;
    if(previous?.childNodes?.length)root.replaceChildren(...previous.childNodes);
    this.root=root;
    root.setAttribute('aria-busy',String(this.busy));
    root.addEventListener('input',event=>{
      if(event.target.matches('[data-spring-search]')){
        const query=event.target.value.toLocaleLowerCase('es');
        root.querySelectorAll('[data-spring-patient]').forEach(card=>card.hidden=!card.querySelector('h2').textContent.toLocaleLowerCase('es').includes(query));
      }else if(event.target.closest('form[data-spring-path]')){
        this.intentVersion++;
        this.dirty=true;event.target.closest('form').dataset.springDirty='1';
      }
    });
    root.addEventListener('submit',event=>{
      const form=event.target.closest('form[data-spring-path]');
      if(!form)return;event.preventDefault();if(this.busy)return;
      const body=new URLSearchParams(new FormData(form));
      this.requestLoad(form.dataset.springPath,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body});
    });
    root.addEventListener('click',event=>{
      if(event.target.closest('summary')?.closest('details')?.querySelector('form[data-spring-path]'))this.intentVersion++;
      if(event.target.closest('[data-spring-refresh]')&&!this.busy){
        if(this.dirty&&!globalThis.confirm('Actualizar descartará los campos sin guardar. ¿Deseas continuar?'))return;
        this.requestLoad();
      }
    });
    if(!previous)this.requestLoad();else this.onUpdated(root);
  }
  remoteChanged(){
    if(!this.root?.isConnected||this.busy)return;
    if(this.dirty){this.message('Hay cambios remotos. Tu borrador se conserva; revisa la versión actual antes de guardar.');return;}
    if([...this.root.querySelectorAll('details[open]')].some(node=>node.querySelector('form[data-spring-path]'))){this.message('Hay cambios remotos. Tu acción se conserva; termina de revisarla o pulsa Actualizar.');return;}
    this.requestLoad();
  }
  requestLoad(path,options){
    this.load(path,options).catch(error=>{
      if(this.active&&this.root?.isConnected)this.message(error.message);
    });
  }
  message(text){
    let message=this.root.querySelector('[data-spring-error]');
    if(!message){message=document.createElement('p');message.dataset.springError='';message.className='message error';message.setAttribute('role','alert');this.root.prepend(message);}
    message.textContent=text;
  }
  async load(path='workspace', options={}){
    if(this.busy)return;
    const allowed={workspace:'GET',patients:'POST','patients/delete':'POST',supervision:'POST'};
    if(allowed[path] !== (options.method??'GET'))throw Error('Operación inválida.');
    let root=this.root;
    const ticket=++this.generation;
    const intent=this.intentVersion;
    const drafts=path==='supervision'?[...root.querySelectorAll('form[data-spring-path="patients"][data-spring-dirty]')]
      .map(form=>Object.fromEntries(new FormData(form))):[];
    this.busy=true;
    root.setAttribute('aria-busy','true');
    root.querySelectorAll('button,input,select,textarea').forEach(node=>{node.dataset.springDisabled=String(node.disabled);node.disabled=true;});
    const controller=new AbortController();this.controller=controller;
    const timeout=setTimeout(()=>controller.abort(),15000);
    try{
      this.check();const token=await this.auth.currentUser.getIdToken();this.check();
      const response=await fetch('/api/spring/'+path,{...options,headers:{...options.headers,Authorization:'Bearer '+token},
        credentials:'omit',cache:'no-store',redirect:'error',signal:controller.signal});
      this.check();root=this.root;if(ticket!==this.generation || !root?.isConnected)return;
      const type=response.headers.get('content-type')??'';
      if(type.startsWith('text/html') && [200,409,422,503].includes(response.status)){
        const html=await response.text();this.check();
        root=this.root;if(ticket!==this.generation || !root?.isConnected)return;
        if(path==='workspace'&&intent!==this.intentVersion){this.message('Hay cambios remotos. Tu acción se conserva; termina de revisarla o pulsa Actualizar.');return;}
        this.html=html;this.loaded=Date.now();root.innerHTML=html;
        this.dirty=response.status!==200;
        if(path==='patients'&&this.dirty){const draft=root.querySelector('[data-spring-create] form');if(draft)draft.dataset.springDirty='1';}
        for(const draft of drafts){
          const forms=[...root.querySelectorAll('form[data-spring-path="patients"]')];
          const form=draft.revision==='0'?root.querySelector('[data-spring-create] form'):forms.find(form=>form.elements.namedItem('id').value===draft.id);
          if(form){for(const [name,value] of Object.entries(draft)){const field=form.elements.namedItem(name);if(field)field.value=value;}
            form.dataset.springDirty='1';form.closest('details').open=true;this.dirty=true;}
        }
        this.onUpdated(root);
      }else{
        const result=await response.json().catch(()=>({}));
        throw Error(result.error??(response.status===401?'La sesión venció o no está verificada. Actualiza tu acceso.':'No se pudo completar la operación.'));
      }
    }catch(error){
      root=this.root;
      if(!this.active || ticket!==this.generation || !root?.isConnected)return;
      this.message(error.name==='AbortError'?'La conexión tardó demasiado. El borrador se conserva. Reintenta o actualiza para comprobar el resultado.':error instanceof TypeError?'No se pudo conectar. Tu borrador se conserva para reintentar.':error.message);
      if(!root.querySelector('[data-spring-refresh]')){
        const retry=document.createElement('button');retry.type='button';retry.dataset.springRefresh='';retry.textContent='Reintentar';root.append(retry);
      }
    }finally{
      clearTimeout(timeout);if(ticket===this.generation){this.busy=false;
        const liveRoot=this.root;
        liveRoot?.setAttribute('aria-busy','false');
        liveRoot?.querySelectorAll('[data-spring-disabled]').forEach(node=>{node.disabled=node.dataset.springDisabled==='true';delete node.dataset.springDisabled;});
      }
    }
  }
}
