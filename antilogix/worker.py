import asyncio
import json
import importlib
import traceback
from antilogix.services.queue import QueueService
from antilogix.container import ServiceContainer

async def start_worker():
    queue = QueueService.get_instance()
    container = ServiceContainer.get_instance()
    
    print("👷 Background Worker Started. Waiting for jobs...")
    
    while True:
        try:
            # 1. Check for work
            job = await queue.fetch_pending()
            
            if job:
                print(f"👷 Picking up Job: {job['job_id']}")
                data = json.loads(job['input_data'])
                kwargs = data.get('kwargs', {})
                
                try:
                    target_path = data.get("target")
                    if not target_path:
                        raise ValueError("Job data missing 'target' key (e.g., 'app.agents.writer.ContentWriterAgent')")

                    # 2. Instantiate dynamically
                    module_name, obj_name = target_path.rsplit(".", 1)
                    module = importlib.import_module(module_name)
                    target_obj = getattr(module, obj_name)

                    # 3. Run the target
                    if isinstance(target_obj, type):
                        # It's a class definition, instantiate it
                        instance = target_obj(name="BackgroundBot")
                        from antilogix.agents.base import BaseAgent
                        
                        if isinstance(instance, BaseAgent):
                            # Default standard behavior for BaseAgent
                            user_input = kwargs.get('topic') or kwargs.get('user_input') or str(kwargs)
                            result = await instance.think(user_input)
                        elif hasattr(instance, "run"):
                            if asyncio.iscoroutinefunction(instance.run):
                                result = await instance.run(**kwargs)
                            else:
                                result = instance.run(**kwargs)
                        else:
                            raise ValueError(f"Target class {obj_name} unsupported.")

                    elif callable(target_obj):
                        if asyncio.iscoroutinefunction(target_obj):
                            result = await target_obj(**kwargs)
                        else:
                            result = target_obj(**kwargs)
                    else:
                        raise TypeError(f"Target {target_path} is neither a class nor a function")

                    # 4. Save Result
                    await queue.complete(job['job_id'], str(result))
                    print(f"✅ Job {job['job_id']} Completed.")

                except Exception as execution_err:
                    error_msg = str(execution_err)
                    print(f"❌ Job {job['job_id']} execution Failed: {error_msg}")
                    await queue.set_failed(job['job_id'], error_msg)

            else:
                # No work? Sleep for 2 seconds to save CPU
                await asyncio.sleep(2)
                
        except Exception as e:
            print(f"❌ Worker Loop Error: {e}")
            await asyncio.sleep(5)