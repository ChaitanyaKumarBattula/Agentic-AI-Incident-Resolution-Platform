"""P05 Agentic AI deployment controller. All chargeable actions need explicit consent.
Uses the installed AWS CLI, Docker, Terraform and kubectl; no embedded credentials.
"""
import argparse, base64, hashlib, ipaddress, json, os, re, shutil, subprocess, sys, tarfile, time, urllib.request, urllib.error
from datetime import datetime
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
RUNTIME=HERE/"runtime.auto.tfvars.json"
KUBECONFIG=HERE/"kubeconfig"
EVIDENCE=HERE/"evidence"/datetime.now().strftime("%Y%m%d-%H%M%S")
EVIDENCE.mkdir(parents=True,exist_ok=True)
ENV=os.environ.copy()
SUMMARY=EVIDENCE/"summary.txt"
CFG={}
ACCOUNT=""
REGION=""
SECRET_VALUES=[]

def say(message):
    print(message,flush=True)
    with SUMMARY.open("a",encoding="utf-8") as f: f.write(message+"\n")
def redact(s):
    for v in SECRET_VALUES:
        if v:s=s.replace(v,"[REDACTED]")
    return s
def run(*args, input=None, sensitive=False, allow_fail=False, echo=False):
    # Sensitive values go via stdin/environment, never as command-line options.
    p=subprocess.run([str(x) for x in args],cwd=HERE,env=ENV,input=input,
                     text=True,encoding="utf-8",errors="replace",stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if echo and not sensitive: print(redact(p.stdout),end="",flush=True)
    if p.returncode and not allow_fail:
        if not sensitive:say(redact(p.stderr[-4000:]))
        raise RuntimeError(f"{Path(str(args[0])).name} failed (exit {p.returncode})")
    return p
def aws(*args,sensitive=False):
    return run("aws",*args,"--region",REGION,"--no-cli-pager",sensitive=sensitive).stdout
def aj(*args,sensitive=False):
    return json.loads(aws(*args,"--output","json",sensitive=sensitive))
def tf(*args,**kw):return run("terraform",*args,**kw)
def kube(*args,**kw):return run("kubectl","--kubeconfig",KUBECONFIG,*args,**kw)
def kj(*args):return json.loads(kube(*args,"-o","json").stdout)
def consent(word,description):
    say(description)
    if input(f"Type {word} to continue: ").strip()!=word:raise RuntimeError("Approval declined; stopped without this action")
def read_tfvars():
    values={}
    for line in (HERE/"terraform.tfvars").read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):continue
        k,sep,v=line.partition("=")
        if not sep:raise ValueError("Expected literal tfvars assignment")
        values[k.strip()]=json.loads(v.strip())
    return values
def configure():
    global CFG,REGION,ACCOUNT
    CFG=read_tfvars();REGION=CFG["aws_region"]
    if bool(CFG["certificate_arn"])!=bool(CFG["application_domain"]):raise ValueError("Set both ACM certificate ARN and matching domain, or leave both blank")
    for exe in ("aws","terraform","kubectl","docker"):
        if not shutil.which(exe):raise RuntimeError(f"{exe} is not installed or not on PATH")
    cred=json.loads((HERE/"Credential_file.json").read_text())
    profile=cred.get("aws_profile","").strip()
    if not profile:
        profile=input("Existing AWS CLI profile name: ").strip()
        if not profile:raise ValueError("A configured AWS CLI profile is required")
        cred["aws_profile"]=profile
        (HERE/"Credential_file.json").write_text(json.dumps(cred,indent=2))
    for key in ("AWS_ACCESS_KEY_ID","AWS_SECRET_ACCESS_KEY","AWS_SESSION_TOKEN","AWS_SECURITY_TOKEN","AWS_DEFAULT_PROFILE"):
        ENV.pop(key,None)
    ENV["AWS_PROFILE"]=profile
    ENV["AWS_DEFAULT_REGION"]=REGION
    ENV["AWS_REGION"]=REGION
    ENV["AWS_PAGER"]=""
    try: identity=aj("sts","get-caller-identity")
    except RuntimeError:
        if cred.get("authentication_method")!="sso":raise
        subprocess.run(["aws","sso","login","--profile",profile],env=ENV,check=True)
        identity=aj("sts","get-caller-identity")
    ACCOUNT=identity["Account"]
    expected=cred.get("aws_account_id")
    if expected and expected!=ACCOUNT:raise ValueError("AWS account differs from credential configuration")
    if not expected:
        consent("ACCOUNT",f"Authenticated account {ACCOUNT} in {REGION}. Confirm this is the intended AWS account.")
        cred["aws_account_id"]=ACCOUNT
        (HERE/"Credential_file.json").write_text(json.dumps(cred,indent=2))
    say(f"Authenticated AWS account {ACCOUNT}, region {REGION}")
def preflight():
    # Select a genuinely orderable PostgreSQL 17 minor for the requested class.
    order=aj("rds","describe-orderable-db-instance-options","--engine","postgres","--db-instance-class",CFG["db_instance_class"])
    versions={o["EngineVersion"] for o in order["OrderableDBInstanceOptions"] if o.get("MultiAZCapable") and o["EngineVersion"].split(".")[0]==CFG["postgres_version"].split(".")[0]}
    if not versions:raise RuntimeError("Requested PostgreSQL version/class cannot be ordered Multi-AZ in this region")
    version=max(versions,key=lambda v:tuple(int(x) for x in re.findall(r"\d+",v)))
    azs=sorted(x["ZoneName"] for x in aj("ec2","describe-availability-zones","--filters","Name=state,Values=available","Name=zone-type,Values=availability-zone")["AvailabilityZones"])[:2]
    if len(azs)!=2:raise RuntimeError("Two available standard AZs required")
    offer=aj("ec2","describe-instance-type-offerings","--location-type","availability-zone","--filters",f"Name=instance-type,Values={CFG['instance_type']}")
    if not set(azs)<= {o["Location"] for o in offer["InstanceTypeOfferings"]}:raise RuntimeError("Requested EC2 type unavailable in both selected AZs")
    if CFG["db_multi_az"] is not True or CFG["redis_replicas"]<1:raise RuntimeError("This approved baseline requires Multi-AZ database and Redis replica")
    existing=json.loads(RUNTIME.read_text()) if RUNTIME.exists() else {}
    if existing and existing["aws_account_id"]!=ACCOUNT:raise RuntimeError("State configuration belongs to another account")
    ip=ipaddress.ip_address(input("Your current public IPv4 (for EKS API and ALB /32): ").strip()) if not existing else ipaddress.ip_address(existing["operator_cidr"].split("/")[0])
    if ip.version!=4 or not ip.is_global:raise ValueError("A globally routable IPv4 is required")
    if not existing:
        existing={"aws_account_id":ACCOUNT,"operator_cidr":str(ip)+"/32","postgres_version":version,"deploy_endpoints":False}
        RUNTIME.write_text(json.dumps(existing,indent=2))
    say(f"Preflight: {azs}; RDS PostgreSQL {existing['postgres_version']}; restricted operator CIDR {existing['operator_cidr']}")
    eks=aj("eks","describe-cluster-versions","--cluster-versions",CFG["kubernetes_version"])
    if not any(v.get("clusterVersion")==CFG["kubernetes_version"] for v in eks.get("clusterVersions",[])):
        raise RuntimeError("Configured EKS version is not available")
    for addon in ("eks-pod-identity-agent","amazon-cloudwatch-observability"):
        available=aj("eks","describe-addon-versions","--addon-name",addon,"--kubernetes-version",CFG["kubernetes_version"])
        if not available.get("addons"):raise RuntimeError("Required EKS add-on unavailable: "+addon)
    redis_versions=aj("elasticache","describe-cache-engine-versions","--engine","redis","--engine-version",CFG["redis_version"])
    if not redis_versions.get("CacheEngineVersions"):raise RuntimeError("Configured Redis version is unavailable")
    say("EC2/RDS offerings and EKS/Redis versions verified. SageMaker capacity, quotas and billing eligibility are not guaranteed.")
def init():
    tf("init","-input=false",echo=True)
    tf("validate",echo=True)
def planned(name, destroy=False):
    plan=HERE/name
    tf("plan","-input=false",*(["-destroy"] if destroy else []),f"-out={plan}",echo=True)
    return plan
def apply(plan,word):
    consent(word,"Review the plan, AWS Billing and charges. NAT, EKS, EC2, RDS Multi-AZ, Redis and SageMaker may incur substantial continuing cost.")
    tf("apply","-input=false",plan,echo=True)
def outputs():
    return {k:v["value"] for k,v in json.loads(tf("output","-json",sensitive=True).stdout).items()}
def connect_cluster(o):
    aws("eks","update-kubeconfig","--name",o["cluster_name"],"--kubeconfig",str(KUBECONFIG))
    kube("get","nodes",echo=True)
def secret(arn):
    value=json.loads(aj('secretsmanager','get-secret-value','--secret-id',arn,sensitive=True)['SecretString'])
    SECRET_VALUES.extend(str(v) for v in value.values())
    return value

def verify_models():
    reg=json.loads((ROOT/'models/supplied/manifest.json').read_text())
    for name,meta in reg['artifacts'].items():
        if hashlib.sha256((ROOT/name.replace(chr(92),'/')).read_bytes()).hexdigest()!=meta['sha256']:
            raise RuntimeError('Model checksum mismatch: '+name)
    say('Verified both supplied model hashes')
def build():
    verify_models()
    for kind,df in [('application','Dockerfile.cloud'),('inference','Dockerfile.inference')]:
        run('docker','build','--platform','linux/amd64','-f',HERE/df,'-t','p05-'+kind+':local',ROOT,echo=True)
    for kind,image in [('ollama','ollama/ollama:0.13.5'),('prometheus','prom/prometheus:v3.5.0'),('grafana','grafana/grafana:12.1.1')]:
        run('docker','pull','--platform','linux/amd64',image,echo=True)
        run('docker','tag',image,'p05-'+kind+':local')
def publish(o):
    registry=o['ecr_url'].split('/')[0]
    token=aws('ecr','get-login-password',sensitive=True)
    SECRET_VALUES.append(token.strip())
    run('docker','login','--username','AWS','--password-stdin',registry,input=token,sensitive=True)
    digests={}
    for kind in ('application','inference','ollama','prometheus','grafana'):
        tag=kind+'-'+datetime.now().strftime('%Y%m%d%H%M%S%f')
        target=o['ecr_url']+':'+tag
        run('docker','tag','p05-'+kind+':local',target)
        run('docker','push',target,echo=True)
        d=aj('ecr','describe-images','--repository-name',o['ecr_name'],'--image-ids','imageTag='+tag)['imageDetails'][0]['imageDigest']
        digests[kind]=o['ecr_url']+'@'+d
    folder=HERE/'build';folder.mkdir(exist_ok=True)
    archive=folder/'incident_models.tar.gz'
    with tarfile.open(archive,'w:gz') as z:
        for name in ('incident_classifier.joblib','anomaly_detector.joblib','manifest.json'):
            z.add(ROOT/'models'/'supplied'/name,arcname=name)
    key='models/incident/'+hashlib.sha256(archive.read_bytes()).hexdigest()+'/model.tar.gz'
    aws('s3','cp',str(archive),f's3://{o["bucket"]}/{key}','--only-show-errors')
    aws('s3','sync',str(ROOT/'knowledge_base'),f's3://{o["bucket"]}/runbooks/','--only-show-errors')
    return digests,{'INCIDENT':key}
def apply_json(obj,sensitive=False):
    kube('apply','-f','-',input=json.dumps(obj),sensitive=sensitive,echo=not sensitive)
def meta(name):return {'name':name,'namespace':'p05'}
def envsecret(name):return [{'secretRef':{'name':name}}]
def ksecret(name,values):apply_json({'apiVersion':'v1','kind':'Secret','metadata':meta(name),'type':'Opaque','stringData':values},sensitive=True)
def deploy_workload(o,images):
    connect_cluster(o)
    apply_json({'apiVersion':'v1','kind':'Namespace','metadata':{'name':'p05'}})
    apply_json({'apiVersion':'v1','kind':'ServiceAccount','metadata':meta('p05-app')})
    sec=secret(o['app_secret_arn']); master=secret(o['db_master_secret_arn'])
    settings={'DB_HOST':o['db_host'],'DB_PASSWORD':sec['db_runtime'],'REDIS_HOST':o['redis_host'],'REDIS_PASSWORD':sec['redis_password'],'AWS_REGION':REGION,'INCIDENT_ENDPOINT':o['sage_endpoints']['INCIDENT'],'DEMO_PASSWORD':sec['demo_password'],'OPERATOR_TOKEN':sec['operator_token'],'APPROVER_TOKEN':sec['approver_token'],'HTTPS_ENABLED':str(o['https_enabled']).lower()}
    ksecret('p05-runtime',settings)
    ksecret('p05-bootstrap',{'DB_HOST':o['db_host'],'DB_PASSWORD':sec['db_runtime'],'DB_MIGRATOR_PASSWORD':sec['db_migrator'],'DB_MASTER_PASSWORD':master['password']})
    # Stop existing single worker before database migration.
    kube('-n','p05','delete','deployment','p05','--ignore-not-found',echo=True)
    kube('-n','p05','delete','job','p05-bootstrap','--ignore-not-found',echo=True)
    try:
        apply_json({'apiVersion':'batch/v1','kind':'Job','metadata':meta('p05-bootstrap'),'spec':{'backoffLimit':0,'template':{'spec':{'restartPolicy':'Never','containers':[{'name':'bootstrap','image':images['application'],'command':['python','-m','p05_cloud.bootstrap'],'envFrom':envsecret('p05-bootstrap')}]}}}})
        kube('-n','p05','wait','--for=condition=complete','job/p05-bootstrap','--timeout=900s',echo=True)
    finally:
        kube('-n','p05','delete','job','p05-bootstrap','--ignore-not-found',allow_fail=True)
        kube('-n','p05','delete','secret','p05-bootstrap','--ignore-not-found',allow_fail=True)
    labels={'app':'p05'}
    app={'name':'web','image':images['application'],'envFrom':envsecret('p05-runtime'),'ports':[{'containerPort':8000},{'containerPort':9000}],
        'resources':{'requests':{'cpu':'500m','memory':'1Gi'},'limits':{'cpu':'2','memory':'4Gi'}},
        'securityContext':{'allowPrivilegeEscalation':False,'runAsNonRoot':True,'runAsUser':10001,'capabilities':{'drop':['ALL']}},
        'startupProbe':{'httpGet':{'path':'/api/health','port':8000},'periodSeconds':10,'failureThreshold':160},
        'readinessProbe':{'httpGet':{'path':'/api/health','port':8000},'periodSeconds':10,'timeoutSeconds':8}}
    llm={'name':'ollama','image':images['ollama'],'command':['/bin/sh','-c'],'args':['ollama serve & pid=$!; until ollama list >/dev/null 2>&1; do sleep 3; done; ollama pull qwen2.5:1.5b || exit 1; wait "$pid"'],
        'env':[{'name':'OLLAMA_HOST','value':'127.0.0.1:11434'},{'name':'OLLAMA_NUM_PARALLEL','value':'1'},{'name':'OLLAMA_MODELS','value':'/models'}],
        'volumeMounts':[{'name':'ollama-cache','mountPath':'/models'}],
        'resources':{'requests':{'cpu':'2','memory':'5Gi'},'limits':{'cpu':'3','memory':'8Gi'}},'securityContext':{'allowPrivilegeEscalation':False,'capabilities':{'drop':['ALL']}}}
    spec={'serviceAccountName':'p05-app','containers':[app,llm],'volumes':[{'name':'ollama-cache','emptyDir':{'sizeLimit':'20Gi'}}]}
    apply_json({'apiVersion':'apps/v1','kind':'Deployment','metadata':meta('p05'),'spec':{'replicas':1,'strategy':{'type':'Recreate'},'selector':{'matchLabels':labels},'template':{'metadata':{'labels':labels},'spec':spec}}})
    apply_json({'apiVersion':'v1','kind':'Service','metadata':meta('p05'),'spec':{'type':'NodePort','externalTrafficPolicy':'Local','selector':labels,'ports':[{'name':'web','port':8000,'targetPort':8000,'nodePort':30080}]}})
    apply_json({'apiVersion':'v1','kind':'Service','metadata':meta('p05-metrics'),'spec':{'selector':labels,'ports':[{'port':9000,'targetPort':9000}]}})
    kube('-n','p05','rollout','status','deployment/p05','--timeout=1800s',echo=True)
    from p05_cloud.observability import deploy_monitoring
    deploy_monitoring(apply_json,ksecret,images,sec['grafana_password'])
    for name in ('prometheus','grafana'):kube('-n','p05','rollout','status','deployment/'+name,'--timeout=600s',echo=True)
def smoke(o):
    sec=secret(o['app_secret_arn'])
    cmd=['kubectl','--kubeconfig',str(KUBECONFIG),'-n','p05','port-forward','service/p05','18000:8000','--address','127.0.0.1']
    p=subprocess.Popen(cmd,env=ENV,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    base='http://127.0.0.1:18000'
    def request(path,data=None,token=None):
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        with urllib.request.urlopen(urllib.request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers=headers),timeout=120) as resp:return json.load(resp)
    try:
        for _ in range(30):
            try:h=request('/api/health');break
            except OSError:time.sleep(2)
        else:raise RuntimeError('Health check unavailable')
        if h.get('status')!='ready':raise RuntimeError('Runtime health failed')
        identity=request('/api/v3/identity',token=sec['operator_token'])
        if identity.get('role')!='HR01':raise RuntimeError('Identity check failed')
        # Execute inference using the real hosted model from inside the workload IAM identity.
        code="from p05_cloud.runtime import RemoteModels; from src.lab import FEATURES; print(RemoteModels().predict({k:0 for k in FEATURES})['label'])"
        kube('-n','p05','exec','deployment/p05','-c','web','--','python','-c',code,echo=True)
        say('Cloud smoke: PostgreSQL, Redis, Ollama, operator authentication and SageMaker inference passed')
    finally:
        p.terminate()
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:p.kill()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',nargs='?',default='plan',choices=['plan','deploy','tunnel','metrics','credentials','destroy'])
    action=parser.parse_args().action
    configure()
    if action in ('plan','deploy'):preflight()
    init()
    if action=='plan':planned('foundation.tfplan');return
    if action=='deploy':
        build() # no AWS resources created yet
        apply(planned('foundation.tfplan'),'APPLY')
        o=outputs();images,keys=publish(o)
        values=json.loads(RUNTIME.read_text());values.update(deploy_endpoints=True,inference_image=images['inference'],model_keys=keys)
        RUNTIME.write_text(json.dumps(values,indent=2))
        apply(planned('endpoints.tfplan'),'ENDPOINTS')
        o=outputs();deploy_workload(o,images);smoke(o)
    elif action=='credentials':
        o=outputs();v=secret(o['app_secret_arn']);print('Username: CloudEngineer\nPassword: '+v['demo_password']+'\nOperator token: '+v['operator_token']+'\nApprover token: '+v['approver_token']+'\nGrafana admin password: '+v['grafana_password'])
    elif action=='tunnel':
        o=outputs();connect_cluster(o);print('Open http://127.0.0.1:18000 in Chrome. Ctrl+C to close.')
        subprocess.run(['kubectl','--kubeconfig',str(KUBECONFIG),'-n','p05','port-forward','service/p05','18000:8000','--address','127.0.0.1'],env=ENV,check=True)
    elif action=='metrics':
        o=outputs();connect_cluster(o);print('Grafana on http://127.0.0.1:13000 (user admin).')
        subprocess.run(['kubectl','--kubeconfig',str(KUBECONFIG),'-n','p05','port-forward','service/grafana','13000:3000','--address','127.0.0.1'],env=ENV,check=True)
    elif action=='destroy':
        consent('DESTROY','This removes the demo infrastructure and stored synthetic data. Review backup needs before continuing.')
        o=outputs()
        try:connect_cluster(o);kube('delete','namespace','p05','--ignore-not-found',allow_fail=True,echo=True)
        except Exception:say('Cluster cleanup unavailable; proceeding with Terraform plan for review')
        apply(planned('destroy.tfplan',destroy=True),'CONFIRM-DESTROY')
        RUNTIME.unlink(missing_ok=True)

if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as e:
        say('STOPPED: '+redact(str(e)));sys.exit(1)
